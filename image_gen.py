from __future__ import annotations

import base64
import json
import os
import random
import re
import shutil
import struct
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import httpx

from core import paths as core_paths

COMFY_DIR: Path = core_paths.find_comfyui_dir() or (core_paths.DATA_DIR / "ComfyUI")
COMFY_URL = os.environ.get("LOCALAI_COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
DEFAULT_CAPTURES_DIR = core_paths.CAPTURES_DIR / "generated"
COMFY_PID_FILE = core_paths.LOGS_DIR / "comfyui_agent.pid"

DEFAULT_NEGATIVE = (
    "deformed, disfigured, ugly, bad anatomy, incorrect anatomy, wrong proportions, distorted body proportions, "
    "extra limbs, extra arms, extra legs, extra hands, extra fingers, extra digits, missing fingers, fused fingers, "
    "mutated hands, malformed limbs, floating limbs, disconnected limbs, asymmetrical eyes, cross-eyed, cloned face, "
    "long neck, unnatural pose, twisted torso, double head, duplicate body parts, weird anatomy, "
    "blurry, out of focus, low resolution, low quality, worst quality, normal quality, jpeg artifacts, "
    "compression artifacts, grainy, pixelated, overexposed, plastic skin, doll-like, uncanny valley, "
    "watermark, signature, logo, username, text overlay, cropped"
)

ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "auto": (1024, 1024),
    "1:1": (1024, 1024),
    "16:9": (1280, 736),
    "9:16": (736, 1280),
    "4:3": (1152, 896),
    "3:4": (896, 1152),
    "3:2": (1216, 832),
    "2:3": (832, 1216),
    "21:9": (1344, 576),
    "9:21": (576, 1344),
}

IMAGE_MODEL_IDS = ("noctq_v4", "moss", "auto")
_BUILTIN_DM_FILES = frozenset({
    "noctq_v4_int8_convrot.safetensors",
    "moss_image_sft_int8_convrot.safetensors",
})
_VIDEO_MODEL_HINT_RE = re.compile(r"(?:wan2|ltx[-_]?video|hunyuan[-_]?video|mochi|cogvideo|svd|animatediff|ti2v|i2v|t2v)", re.IGNORECASE)
_IMAGE_EXTS = (".safetensors", ".ckpt", ".gguf")


def normalize_image_model(raw: str | None) -> str:
    val = str(raw or "").strip()
    low = val.lower()
    if low in ("moss", "moss_edit", "moss_sft", "moss_nsfw"):
        return "moss"
    if low in ("auto", "otomatik"):
        return "auto"
    if low in ("noctq", "noctq_v4"):
        return "noctq_v4"
    if val.startswith(("ckpt:", "dm:")) and len(val) > 5:
        # Preserve dynamic checkpoint / diffusion model identifiers cleanly
        safe_name = Path(val.split(":", 1)[1]).name
        if safe_name and safe_name.lower().endswith(_IMAGE_EXTS):
            return f"{val.split(':', 1)[0]}:{safe_name}"
    return "noctq_v4"


def resolve_effective_image_model(engine: str | None, avail: dict[str, Any] | None = None) -> str:
    """Resolve UI/API model choice strictly: preserve custom ckpt:/dm: selections when present."""
    info = avail if avail is not None else available_models_summary()
    norm = normalize_image_model(engine)
    if norm.startswith(("ckpt:", "dm:")):
        if any(m.get("id") == norm and m.get("available") for m in (info.get("models") or [])):
            return norm
    if norm == "moss":
        return "moss"
    if info.get("noctq_v4"):
        return "noctq_v4"
    if info.get("moss_sft"):
        return "moss"
    for m in info.get("models") or []:
        if m.get("available") and str(m.get("id") or "").startswith(("ckpt:", "dm:")):
            return str(m["id"])
    return "noctq_v4"

_HUMAN_HINTS = (
    "person", "man", "woman", "girl", "boy", "lady", "gentleman", "portrait",
    "selfie", "face", "body", "model", "character", "couple", "people", "human",
    "bride", "groom", "athlete", "dancer", "singer", "actor", "actress",
    "standing", "sitting", "posing", "nude", "swimsuit", "lingerie",
)


def _bind_reference_tags(prompt: str, ref_count: int, engine: str) -> str:
    """Normalize and bind explicit <imageN> / Picture N tags when reference images are attached."""
    clean = prompt.strip()
    if ref_count <= 0:
        return clean
    if engine == "noctq_v4":
        # Convert 'Image 1', 'Picture 2', 'Görsel 1', 'image_1', 'ref 1' -> '<image1>' (when not already wrapped)
        pattern = re.compile(
            r"(?<!<)\b(?:image|img|picture|pic|photo|ref|reference|gorsel|görsel|resim)[\s_#-]*([1-6])\b(?!>)",
            re.IGNORECASE,
        )
        def _repl(m: re.Match[str]) -> str:
            idx = int(m.group(1))
            return f"<image{idx}>" if 1 <= idx <= ref_count else m.group(0)
        clean = pattern.sub(_repl, clean)
        ordinals = (
            (1, r"\bfirst\s+(?:reference\s+)?(?:image|picture|photo)\b"),
            (2, r"\bsecond\s+(?:reference\s+)?(?:image|picture|photo)\b"),
            (3, r"\bthird\s+(?:reference\s+)?(?:image|picture|photo)\b"),
            (4, r"\bfourth\s+(?:reference\s+)?(?:image|picture|photo)\b"),
        )
        for idx, ord_pat in ordinals:
            if idx <= ref_count:
                clean = re.sub(ord_pat, f"<image{idx}>", clean, flags=re.IGNORECASE)

        missing = [i for i in range(1, ref_count + 1) if f"<image{i}>" not in clean]
        if missing:
            tags_str = ", ".join(f"<image{i}>" for i in range(1, ref_count + 1))
            if ref_count == 1:
                clean = (
                    f"Using <image1> as the exact visual reference (faithfully preserving the exact subject facial identity, "
                    f"features, hair, and core appearance): {clean}"
                )
            elif len(missing) == ref_count:
                clean = (
                    f"Combine all attached references ({tags_str}) faithfully into one coherent photograph, preserving the exact "
                    f"identity/face/hair/clothing of the subject and the exact setting/architecture/lighting from their respective "
                    f"references ({tags_str}): {clean}"
                )
            else:
                miss_str = ", ".join(f"<image{i}>" for i in missing)
                clean = f"Faithfully incorporate visual elements from {miss_str} alongside referenced inputs: {clean}"
    return clean


def _enhance_prompt_and_negative(prompt: str, negative_prompt: str, *, is_edit: bool = False) -> tuple[str, str]:
    """Ensure anatomical accuracy, proportional coherence, and full defect shielding automatically."""
    clean_p = prompt.strip()
    low_p = clean_p.lower()
    if any(w in low_p for w in _HUMAN_HINTS) or is_edit:
        if "anatomy" not in low_p and "proportions" not in low_p:
            suffix = (
                ", photorealistic natural human anatomy and accurate body proportions, natural balanced posture, "
                "well-formed hands with five natural fingers per hand, coherent eyes and realistic skin texture"
            )
            if is_edit and "preserv" not in low_p:
                suffix += ", faithfully preserving exact subject facial identity, hair, and key elements from the reference images"
            clean_p = f"{clean_p.rstrip(' .')}{suffix}"

    custom_neg = (negative_prompt or "").strip()
    if custom_neg:
        merged_neg = f"{custom_neg.rstrip(', ')}, {DEFAULT_NEGATIVE}"
    else:
        merged_neg = DEFAULT_NEGATIVE
    return clean_p, merged_neg


def _discover_custom_image_models() -> list[dict[str, Any]]:
    """Scan ComfyUI checkpoints, diffusion_models, and unet folders for user-downloaded image models."""
    found: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    scan_specs = (
        ("ckpt", COMFY_DIR / "models" / "checkpoints", "Checkpoint (SD/SDXL/Pony)"),
        ("dm", COMFY_DIR / "models" / "diffusion_models", "Diffusion / UNET"),
        ("dm", COMFY_DIR / "models" / "unet", "Diffusion / UNET"),
    )
    for prefix, folder, kind_label in scan_specs:
        if not folder.is_dir():
            continue
        for fp in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
            if not fp.is_file() or fp.suffix.lower() not in _IMAGE_EXTS:
                continue
            low = fp.name.lower()
            if low in _BUILTIN_DM_FILES or "mmproj" in low or _VIDEO_MODEL_HINT_RE.search(low):
                continue
            mid = f"{prefix}:{fp.name}"
            if mid in seen_ids:
                continue
            seen_ids.add(mid)
            stem = fp.stem
            short = stem[:16] + ("…" if len(stem) > 16 else "")
            size_gb = round(fp.stat().st_size / (1024.0 ** 3), 2)
            found.append({
                "id": mid,
                "filename": fp.name,
                "label": stem,
                "short": short,
                "desc": f"{kind_label} · {size_gb} GB",
                "kind": "checkpoint" if prefix == "ckpt" else "diffusion",
                "size_gb": size_gb,
                "available": True,
            })
    return found


def available_models_summary() -> dict[str, Any]:
    """Inspect all built-in and user-downloaded image models installed in ComfyUI."""
    dm_dir = COMFY_DIR / "models" / "diffusion_models"
    lora_dir = COMFY_DIR / "models" / "loras"
    comfy_ok = (COMFY_DIR / "main.py").is_file()
    noctq_ok = (dm_dir / "NoctQ_V4_int8_convrot.safetensors").is_file()
    moss_sft_ok = (dm_dir / "moss_image_sft_int8_convrot.safetensors").is_file()
    moss_edit_ok = (lora_dir / "moss_image_edit_lora_rank_64_bf16.safetensors").is_file()
    moss_nsfw_ok = (lora_dir / "MOSS-Image-NSFW-Uncensored-LoRA-ComfyUI.safetensors").is_file()
    custom_models = _discover_custom_image_models() if comfy_ok else []
    models: list[dict[str, Any]] = [
        {
            "id": "noctq_v4",
            "label": "NoctQ V4",
            "short": "NoctQ V4",
            "desc": "Sansürsüz · Referans kimliğine en sadık ve keskin",
            "kind": "builtin",
            "available": bool(comfy_ok and noctq_ok),
        },
        {
            "id": "moss",
            "label": "MOSS NSFW",
            "short": "MOSS",
            "desc": "MOSS SFT + NSFW LoRA (Metin & Edit)",
            "kind": "builtin",
            "available": bool(comfy_ok and moss_sft_ok),
        },
        {
            "id": "auto",
            "label": "Otomatik",
            "short": "Oto",
            "desc": "Varsayılan olarak NoctQ V4 kullanır",
            "kind": "builtin",
            "available": bool(comfy_ok and (noctq_ok or moss_sft_ok or custom_models)),
        },
        *custom_models,
    ]
    return {
        "comfy_exists": comfy_ok,
        "comfy_dir": str(COMFY_DIR),
        "noctq_v4": noctq_ok,
        "moss_sft": moss_sft_ok,
        "moss_edit_lora": moss_edit_ok,
        "moss_nsfw_lora": moss_nsfw_ok,
        "custom_count": len(custom_models),
        "models": models,
    }


def is_comfyui_running(base_url: str = COMFY_URL) -> bool:
    try:
        with httpx.Client(timeout=1.5) as hc:
            r = hc.get(f"{base_url}/system_stats")
            return r.status_code == 200
    except Exception:
        return False


def _sleep_cancellable(seconds: float, is_cancelled: Callable[[], bool] | None) -> bool:
    """Sleep in 0.15s chunks; return True if cancelled early."""
    end = time.monotonic() + max(0.0, seconds)
    while time.monotonic() < end:
        if is_cancelled and is_cancelled():
            return True
        time.sleep(min(0.15, max(0.01, end - time.monotonic())))
    return bool(is_cancelled and is_cancelled())


def interrupt_comfyui(base_url: str = COMFY_URL) -> None:
    """Abort active ComfyUI generation and clear pending queue quickly without stalling."""
    try:
        with httpx.Client(timeout=0.6) as hc:
            hc.post(f"{base_url}/interrupt")
            hc.post(f"{base_url}/queue", json={"clear": True})
    except Exception:
        pass


def free_comfyui_vram(base_url: str = COMFY_URL) -> None:
    """Tell ComfyUI to unload models and free VRAM cleanly after generation."""
    try:
        with httpx.Client(timeout=5.0) as hc:
            hc.post(f"{base_url}/free", json={"unload_models": True, "free_memory": True})
    except Exception:
        pass


def stop_comfyui(base_url: str = COMFY_URL) -> bool:
    """Free VRAM and terminate agent-managed headless ComfyUI process during passive/shutdown."""
    free_comfyui_vram(base_url)
    stopped = False
    if COMFY_PID_FILE.is_file():
        try:
            pid = int(COMFY_PID_FILE.read_text(encoding="utf-8").strip())
            if pid > 0:
                stopped = core_paths.kill_process_tree(pid, timeout=5.0)
        except Exception:
            pass
        try:
            COMFY_PID_FILE.unlink(missing_ok=True)
        except Exception:
            pass
    return stopped


def _find_comfy_python() -> str | None:
    candidates: list[str] = []
    for rel in (
        COMFY_DIR / ".venv" / "Scripts" / "python.exe",
        COMFY_DIR / "venv" / "Scripts" / "python.exe",
    ):
        if rel.is_file():
            candidates.append(str(rel))
    w_py = shutil.which("python")
    if w_py:
        candidates.append(w_py)
    winapps_py = Path.home() / "AppData" / "Local" / "Microsoft" / "WindowsApps" / "python.exe"
    if winapps_py.exists():
        candidates.append(str(winapps_py))

    seen: set[str] = set()
    for cand in candidates:
        if cand in seen:
            continue
        seen.add(cand)
        try:
            proc = subprocess.run(
                [cand, "-c", "import torch; print(torch.cuda.is_available())"],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0 and "True" in proc.stdout:
                return cand
        except Exception:
            continue
    return None


def _comfy_has_preview_enabled(base_url: str = COMFY_URL) -> bool:
    try:
        with httpx.Client(timeout=2.0) as hc:
            r = hc.get(f"{base_url}/system_stats")
            if r.status_code != 200:
                return False
            argv = [str(a) for a in (r.json().get("system") or {}).get("argv") or []]
            if "--preview-method" in argv:
                idx = argv.index("--preview-method")
                if idx + 1 < len(argv) and argv[idx + 1] != "none":
                    return True
            return False
    except Exception:
        return True


def _comfy_is_idle(base_url: str = COMFY_URL) -> bool:
    try:
        with httpx.Client(timeout=2.0) as hc:
            r = hc.get(f"{base_url}/queue")
            if r.status_code != 200:
                return False
            data = r.json()
            return not data.get("queue_running") and not data.get("queue_pending")
    except Exception:
        return False


def ensure_comfyui_running(
    base_url: str = COMFY_URL,
    *,
    is_cancelled: Callable[[], bool] | None = None,
    status_cb: Callable[[str], None] | None = None,
) -> None:
    """Start ComfyUI API server on 127.0.0.1:8188 with live latent2rgb preview enabled."""
    if is_comfyui_running(base_url):
        if not _comfy_has_preview_enabled(base_url) and COMFY_PID_FILE.is_file() and _comfy_is_idle(base_url):
            if status_cb:
                status_cb("ComfyUI canlı adım önizlemesi için yeniden başlatılıyor...")
            stop_comfyui(base_url)
            time.sleep(1.0)
        else:
            return
    if not (COMFY_DIR / "main.py").is_file():
        raise RuntimeError(f"ComfyUI bulunamadı: {COMFY_DIR}")

    py_exe = _find_comfy_python()
    if not py_exe:
        raise RuntimeError("CUDA destekli ComfyUI Python ortamı bulunamadı.")

    if status_cb:
        status_cb("ComfyUI görsel motoru başlatılıyor...")
    log_dir = core_paths.LOGS_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    log_fp = open(log_dir / "comfyui_agent.log", "ab")
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    proc = subprocess.Popen(
        [
            py_exe,
            "main.py",
            "--listen", "127.0.0.1",
            "--port", "8188",
            "--fast",
            "--fast-disk",
            "--preview-method", "latent2rgb",
            "--preview-size", "512",
            "--async-offload", "4",
        ],
        cwd=str(COMFY_DIR),
        stdout=log_fp,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=creation_flags,
        start_new_session=(os.name != "nt"),
    )
    log_fp.close()
    try:
        COMFY_PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    except Exception:
        pass

    deadline = time.monotonic() + 75.0
    while time.monotonic() < deadline:
        if is_cancelled and is_cancelled():
            raise RuntimeError("Görsel motor başlatma kullanıcı tarafından durduruldu.")
        if is_comfyui_running(base_url):
            return
        if _sleep_cancellable(0.7, is_cancelled):
            raise RuntimeError("Görsel motor başlatma kullanıcı tarafından durduruldu.")
    raise RuntimeError(f"ComfyUI 75sn içinde yanıt vermedi (log: {core_paths.LOGS_DIR / 'comfyui_agent.log'}).")


def _upload_reference_image(base_url: str, img_path: Path) -> str:
    raw = img_path.read_bytes()
    ext = img_path.suffix.lower() or ".png"
    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else ("image/webp" if ext == ".webp" else "image/png")
    upload_name = f"localai_ref_{uuid.uuid4().hex[:8]}{ext}"
    with httpx.Client(timeout=20.0) as hc:
        r = hc.post(
            f"{base_url}/upload/image",
            files={"image": (upload_name, raw, mime)},
            data={"overwrite": "true"},
        )
        r.raise_for_status()
        return str(r.json().get("name") or upload_name)


def build_noctq_workflow(
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    seed: int,
    steps: int = 24,
    cfg: float = 3.0,
    ref_comfy_names: list[str] | None = None,
    preserve_ref_size: bool = False,
) -> dict[str, Any]:
    """Build verified ComfyUI API graph for NoctQ_V4_int8_convrot (Text2Img or Multi-Ref Edit)."""
    refs = [r for r in (ref_comfy_names or []) if r]
    # Keep multi-ref token sequence within 8GB VRAM (768^2 for 2+ refs -> ~35s instead of 140s offloading)
    ref_res = 768 if len(refs) >= 2 else (1024 if refs else max(width, height))
    enc_inputs: dict[str, Any] = {
        "clip": ["2", 0],
        "prompt": prompt,
        "negative_prompt": negative_prompt,
        "vae": ["3", 0],
        "resolution": ref_res,
    }
    use_matched_latent = bool(refs) and preserve_ref_size
    graph: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": "NoctQ_V4_int8_convrot.safetensors", "weight_dtype": "default"},
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "default"},
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"},
        },
        "4": {
            "class_type": "TextEncodeQwenImage21",
            "inputs": enc_inputs,
        },
        "6": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0,
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["4", 1],
                "latent_image": ["4", 2] if use_matched_latent else ["5", 0],
            },
        },
        "7": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["6", 0], "vae": ["3", 0]},
        },
        "8": {
            "class_type": "SaveImage",
            "inputs": {"filename_prefix": "localai_noctq", "images": ["7", 0]},
        },
    }
    for idx, rname in enumerate(refs[:6], start=1):
        nid = str(9 + idx)
        graph[nid] = {"class_type": "LoadImage", "inputs": {"image": rname}}
        enc_inputs[f"images.image_{idx}"] = [nid, 0]
    if not use_matched_latent:
        graph["5"] = {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        }
    return graph


def build_moss_t2i_workflow(
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    seed: int,
    steps: int = 24,
    cfg: float = 3.0,
    nsfw_lora_strength: float = 0.80,
    use_nsfw_lora: bool = True,
) -> dict[str, Any]:
    """Build verified ComfyUI API graph for MOSS SFT Text-to-Image (+ optional Uncensored NSFW LoRA)."""
    graph: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": "moss_image_sft_int8_convrot.safetensors", "weight_dtype": "default"},
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": "qwen3.5_9b_w4a8_gptq.safetensors", "type": "moss_image", "device": "default"},
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "flux2-vae_small.safetensors"},
        },
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": negative_prompt}},
        "6": {
            "class_type": "EmptyFlux2LatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "11": {
            "class_type": "SkipLayerGuidanceDiTSimple",
            "inputs": {
                "model": ["10", 0] if use_nsfw_lora else ["1", 0],
                "double_layers": "",
                "single_layers": "22",
                "start_percent": 0.0,
                "end_percent": 1.0,
            },
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["11", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "localai_moss_t2i", "images": ["8", 0]}},
    }
    if use_nsfw_lora:
        graph["10"] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": ["1", 0],
                "lora_name": "MOSS-Image-NSFW-Uncensored-LoRA-ComfyUI.safetensors",
                "strength_model": nsfw_lora_strength,
            },
        }
    return graph


def build_moss_edit_workflow(
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    seed: int,
    ref_comfy_names: list[str],
    steps: int = 24,
    cfg: float = 3.0,
    nsfw_lora_strength: float = 0.75,
    use_nsfw_lora: bool = True,
) -> dict[str, Any]:
    """Build verified ComfyUI API graph for MOSS Multi-Ref Image Edit + scaled reference latents."""
    pos_inputs: dict[str, Any] = {
        "clip": ["2", 0],
        "vae": ["3", 0],
        "prompt": prompt,
        "edit_format": "Moss-Image-Edit",
        "image_strength": 1.0,
    }
    neg_inputs: dict[str, Any] = {
        "clip": ["2", 0],
        "vae": ["3", 0],
        "prompt": negative_prompt,
        "edit_format": "Moss-Image-Edit",
        "image_strength": 1.0,
    }
    max_mp = 0.65 if len(ref_comfy_names) >= 2 else 1.25
    target_mp = max(0.25, min(max_mp, round((width * height) / (1024.0 * 1024.0), 2)))
    graph: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": "moss_image_sft_int8_convrot.safetensors", "weight_dtype": "default"},
        },
        "12": {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {"model": ["1", 0], "lora_name": "moss_image_edit_lora_rank_64_bf16.safetensors", "strength_model": 1.0},
        },
        "11": {
            "class_type": "SkipLayerGuidanceDiTSimple",
            "inputs": {
                "model": ["10", 0] if use_nsfw_lora else ["12", 0],
                "double_layers": "",
                "single_layers": "22",
                "start_percent": 0.0,
                "end_percent": 1.0,
            },
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": "qwen3.5_9b_w4a8_gptq.safetensors", "type": "moss_image", "device": "default"},
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "flux2-vae_small.safetensors"},
        },
        "4": {"class_type": "TextEncodeMOSSImageEdit", "inputs": pos_inputs},
        "5": {"class_type": "TextEncodeMOSSImageEdit", "inputs": neg_inputs},
        "6": {
            "class_type": "EmptyFlux2LatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["11", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
            },
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["7", 0], "vae": ["3", 0]},
        },
        "9": {
            "class_type": "SaveImage",
            "inputs": {"filename_prefix": "localai_moss", "images": ["8", 0]},
        },
    }
    if use_nsfw_lora:
        graph["10"] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": ["12", 0],
                "lora_name": "MOSS-Image-NSFW-Uncensored-LoRA-ComfyUI.safetensors",
                "strength_model": nsfw_lora_strength,
            },
        }
    for idx, rname in enumerate([r for r in ref_comfy_names if r][:4]):
        load_id = str(101 + idx)
        scale_id = str(201 + idx)
        graph[load_id] = {"class_type": "LoadImage", "inputs": {"image": rname}}
        graph[scale_id] = {
            "class_type": "ImageScaleToTotalPixels",
            "inputs": {
                "image": [load_id, 0],
                "upscale_method": "lanczos",
                "megapixels": target_mp,
                "resolution_steps": 32,
            },
        }
        pos_inputs[f"images.image_{idx}"] = [scale_id, 0]
        neg_inputs[f"images.image_{idx}"] = [scale_id, 0]
    return graph


def _parse_comfy_preview_frame(payload: bytes) -> tuple[str, bytes] | None:
    """Decode ComfyUI binary WebSocket PREVIEW_IMAGE (1) or PREVIEW_IMAGE_WITH_METADATA (4) frame."""
    if len(payload) < 8:
        return None
    evt_type = struct.unpack(">I", payload[:4])[0]
    if evt_type == 1:  # BinaryEventTypes.PREVIEW_IMAGE
        img_type = struct.unpack(">I", payload[4:8])[0]
        mime = "image/png" if img_type == 2 else "image/jpeg"
        img_bytes = payload[8:]
        return (mime, img_bytes) if img_bytes else None
    if evt_type == 4:  # BinaryEventTypes.PREVIEW_IMAGE_WITH_METADATA
        meta_len = struct.unpack(">I", payload[4:8])[0]
        if len(payload) < 8 + meta_len:
            return None
        mime = "image/jpeg"
        try:
            meta = json.loads(payload[8:8 + meta_len].decode("utf-8", errors="replace"))
            if isinstance(meta, dict) and meta.get("image_type"):
                mime = str(meta["image_type"])
        except Exception:
            pass
        img_bytes = payload[8 + meta_len:]
        return (mime, img_bytes) if img_bytes else None
    return None


def build_checkpoint_workflow(
    ckpt_name: str,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    seed: int,
    steps: int = 24,
    cfg: float = 6.0,
) -> dict[str, Any]:
    """Standard ComfyUI CheckpointLoaderSimple graph for any SD1.5 / SDXL / Pony / Illustrious checkpoint."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt_name}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt, "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["1", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
            },
        },
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "localai_ckpt", "images": ["6", 0]}},
    }


def _pick_matching_encoder_and_vae(model_name: str) -> tuple[str, str, str]:
    """Pick installed ComfyUI text encoder, clip type, and VAE matching a custom diffusion model name."""
    low = model_name.lower()
    te_dir = COMFY_DIR / "models" / "text_encoders"
    vae_dir = COMFY_DIR / "models" / "vae"
    tes = [p.name for p in sorted(te_dir.iterdir()) if p.is_file()] if te_dir.is_dir() else []
    vaes = [p.name for p in sorted(vae_dir.iterdir()) if p.is_file()] if vae_dir.is_dir() else []
    if "qwen" in low or "noctq" in low:
        te = next((n for n in tes if "qwen3vl" in n.lower()), tes[0] if tes else "")
        vae = next((n for n in vaes if "qwen_image" in n.lower()), vaes[0] if vaes else "")
        return te, "qwen_image", vae
    if "moss" in low or "flux" in low:
        te = next((n for n in tes if "qwen3.5" in n.lower() or "t5" in n.lower()), tes[0] if tes else "")
        vae = next((n for n in vaes if "flux2" in n.lower() or "ae" in n.lower()), vaes[0] if vaes else "")
        return te, ("moss_image" if "moss" in low else "flux"), vae
    te = tes[0] if tes else ""
    vae = vaes[0] if vaes else ""
    return te, "stable_diffusion", vae


def build_custom_unet_workflow(
    unet_name: str,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    seed: int,
    steps: int = 24,
    cfg: float = 3.5,
) -> dict[str, Any]:
    """Build ComfyUI graph for a user-dropped diffusion_models/unet safetensors or GGUF file."""
    clip_name, clip_type, vae_name = _pick_matching_encoder_and_vae(unet_name)
    if not clip_name or not vae_name:
        raise RuntimeError(f"'{unet_name}' için uyumlu text_encoder veya VAE bulunamadı ({COMFY_DIR / 'models'}).")
    is_gguf = unet_name.lower().endswith(".gguf")
    loader_node = (
        {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": unet_name}}
        if is_gguf
        else {"class_type": "UNETLoader", "inputs": {"unet_name": unet_name, "weight_dtype": "default"}}
    )
    return {
        "1": loader_node,
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip_name, "type": clip_type, "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae_name}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt, "clip": ["2", 0]}},
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "localai_custom", "images": ["8", 0]}},
    }


def generate_local_image(
    prompt: str,
    *,
    negative_prompt: str = "",
    aspect_ratio: str = "auto",
    steps: int = 24,
    seed: int | None = None,
    reference_path: Path | None = None,
    reference_paths: list[Path] | None = None,
    output_dest: Path | None = None,
    engine: str = "auto",
    base_url: str = COMFY_URL,
    unload_llm_fn: Callable[[], Any] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    status_cb: Callable[[str], None] | None = None,
    preview_cb: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[Path, bytes]:
    """Generate an uncensored image via local ComfyUI, swapping LLM VRAM cleanly on 8GB GPUs."""
    avail = available_models_summary()
    has_any_model = any(m.get("available") for m in (avail.get("models") or []))
    if not avail["comfy_exists"] or not has_any_model:
        raise RuntimeError(f"ComfyUI veya görsel üretim modeli bulunamadı ({COMFY_DIR}).")
    chosen_engine = resolve_effective_image_model(engine, avail)
    if chosen_engine == "moss" and not avail["moss_sft"]:
        raise RuntimeError("MOSS modeli (moss_image_sft_int8_convrot.safetensors) kurulu değil.")
    if chosen_engine == "noctq_v4" and not avail["noctq_v4"]:
        raise RuntimeError("NoctQ V4 modeli (NoctQ_V4_int8_convrot.safetensors) kurulu değil.")

    # Free LLM VRAM first so 8GB RTX 5070 doesn't OOM during diffusion sampling
    if unload_llm_fn is not None:
        if status_cb:
            status_cb("Görsel üretimi için GPU belleği (VRAM) hazırlanıyor...")
        try:
            unloaded = unload_llm_fn()
            if unloaded:
                time.sleep(2.2)
        except Exception:
            pass

    ensure_comfyui_running(base_url, is_cancelled=is_cancelled, status_cb=status_cb)

    clean_aspect = (aspect_ratio or "auto").strip()
    width, height = ASPECT_DIMENSIONS.get(clean_aspect, (1024, 1024))
    used_seed = seed if (seed is not None and seed >= 0) else random.randint(1, 2_147_483_647)
    clamped_steps = max(8, min(50, int(steps or 24)))

    all_refs: list[Path] = []
    if reference_path is not None and reference_path.is_file():
        all_refs.append(reference_path)
    for rp in reference_paths or []:
        if rp.is_file() and rp not in all_refs:
            all_refs.append(rp)

    ref_comfy_names: list[str] = []
    for rp in all_refs[:6]:
        if status_cb:
            status_cb(f"Referans görsel yükleniyor ({rp.name})...")
        ref_comfy_names.append(_upload_reference_image(base_url, rp))

    bound_prompt = _bind_reference_tags(prompt, len(ref_comfy_names), chosen_engine)
    enhanced_prompt, neg = _enhance_prompt_and_negative(
        bound_prompt,
        negative_prompt,
        is_edit=bool(ref_comfy_names),
    )

    if chosen_engine.startswith("ckpt:"):
        ckpt_fname = chosen_engine.split(":", 1)[1]
        workflow = build_checkpoint_workflow(
            ckpt_name=ckpt_fname,
            prompt=enhanced_prompt,
            negative_prompt=neg,
            width=width,
            height=height,
            seed=used_seed,
            steps=clamped_steps,
            cfg=6.0,
        )
        model_label = Path(ckpt_fname).stem
        use_moss = False
    elif chosen_engine.startswith("dm:"):
        dm_fname = chosen_engine.split(":", 1)[1]
        workflow = build_custom_unet_workflow(
            unet_name=dm_fname,
            prompt=enhanced_prompt,
            negative_prompt=neg,
            width=width,
            height=height,
            seed=used_seed,
            steps=clamped_steps,
            cfg=3.5,
        )
        model_label = Path(dm_fname).stem
        use_moss = False
    elif chosen_engine == "moss":
        if clean_aspect == "auto" and all_refs:
            try:
                from PIL import Image as PILImage
                with PILImage.open(all_refs[0]) as rim:
                    rw, rh = rim.size
                scale = (1024 * 1024 / max(1, rw * rh)) ** 0.5
                width = max(512, round((rw * scale) / 32) * 32)
                height = max(512, round((rh * scale) / 32) * 32)
            except Exception:
                pass
        if ref_comfy_names:
            if not avail.get("moss_edit_lora"):
                raise RuntimeError("MOSS Edit LoRA (moss_image_edit_lora_rank_64_bf16.safetensors) bulunamadı.")
            # Do NOT stack T2I NSFW LoRA onto Edit LoRA during reference editing (it degrades subject identity)
            workflow = build_moss_edit_workflow(
                prompt=enhanced_prompt,
                negative_prompt=neg,
                width=width,
                height=height,
                seed=used_seed,
                ref_comfy_names=ref_comfy_names,
                steps=clamped_steps,
                use_nsfw_lora=False,
            )
            model_label = "MOSS Image Edit"
        else:
            workflow = build_moss_t2i_workflow(
                prompt=enhanced_prompt,
                negative_prompt=neg,
                width=width,
                height=height,
                seed=used_seed,
                steps=clamped_steps,
                use_nsfw_lora=bool(avail["moss_nsfw_lora"]),
            )
            model_label = "MOSS SFT + NSFW LoRA" if avail["moss_nsfw_lora"] else "MOSS Image SFT"
        use_moss = True
    else:
        workflow = build_noctq_workflow(
            prompt=enhanced_prompt,
            negative_prompt=neg,
            width=width,
            height=height,
            seed=used_seed,
            steps=clamped_steps,
            cfg=(3.5 if ref_comfy_names else 3.0),
            ref_comfy_names=ref_comfy_names,
            preserve_ref_size=(clean_aspect == "auto"),
        )
        model_label = "NoctQ V4 Uncensored"
        use_moss = False

    client_id = uuid.uuid4().hex[:10]
    dim_txt = "kaynak boyut" if (clean_aspect == "auto" and ref_comfy_names and not use_moss) else f"{width}x{height}"
    if status_cb:
        status_cb(f"{model_label} ile görsel çiziliyor ({dim_txt}, {clamped_steps} adım)...")
    if preview_cb:
        preview_cb(
            {
                "stage": "Model & referanslar hazırlanıyor..." if ref_comfy_names else "Model VRAM'a yükleniyor...",
                "step": 0,
                "total_steps": clamped_steps,
                "percent": 2,
                "model": model_label,
                "aspect": dim_txt,
                "ref_count": len(ref_comfy_names),
                "done": False,
            }
        )

    ws_stop = threading.Event()
    ws_conn_holder: list[Any] = []
    ws_thread: threading.Thread | None = None
    live_state: dict[str, Any] = {
        "step": 0,
        "total": clamped_steps,
        "percent": 3,
        "stage": "Model & referanslar kodlanıyor...",
        "last_frame_ts": 0.0,
        "prompt_id": "",
    }

    def _emit_preview(b64_img: str | None = None, mime_img: str = "image/jpeg") -> None:
        if preview_cb is None:
            return
        payload: dict[str, Any] = {
            "stage": live_state["stage"],
            "step": int(live_state["step"]),
            "total_steps": int(live_state["total"]),
            "percent": int(live_state["percent"]),
            "model": model_label,
            "aspect": dim_txt,
            "ref_count": len(ref_comfy_names),
            "done": False,
        }
        if b64_img:
            payload["mime"] = mime_img
            payload["b64"] = b64_img
        preview_cb(payload)

    def _ws_listener() -> None:
        try:
            import websockets.sync.client as ws_sync
        except Exception:
            return
        ws_url = base_url.replace("https://", "wss://").replace("http://", "ws://") + f"/ws?clientId={client_id}"
        try:
            with ws_sync.connect(ws_url, open_timeout=5, close_timeout=2) as ws:
                ws_conn_holder.append(ws)
                while not ws_stop.is_set():
                    try:
                        msg = ws.recv(timeout=0.4)
                    except TimeoutError:
                        continue
                    except Exception:
                        break
                    if isinstance(msg, (bytes, bytearray)):
                        parsed = _parse_comfy_preview_frame(bytes(msg))
                        if parsed is None:
                            continue
                        now = time.monotonic()
                        if now - float(live_state["last_frame_ts"]) < 0.22:
                            continue
                        live_state["last_frame_ts"] = now
                        pmime, pbytes = parsed
                        b64_s = base64.b64encode(pbytes).decode("ascii")
                        live_state["stage"] = f"Çiziliyor · Adım {live_state['step']}/{live_state['total']}"
                        _emit_preview(b64_s, pmime)
                    elif isinstance(msg, str):
                        try:
                            ev = json.loads(msg)
                        except Exception:
                            continue
                        et = ev.get("type")
                        ed = ev.get("data") or {}
                        target_pid = live_state.get("prompt_id")
                        ev_pid = ed.get("prompt_id")
                        if target_pid and ev_pid and ev_pid != target_pid:
                            continue
                        if et == "executing":
                            nid = ed.get("node")
                            if nid is None:
                                live_state["percent"] = 99
                                live_state["stage"] = "Görsel tamamlanıyor..."
                                _emit_preview()
                            else:
                                ctype = str((workflow.get(str(nid)) or {}).get("class_type") or "")
                                if ctype in ("CLIPLoader", "UNETLoader", "VAELoader", "LoraLoaderModelOnly"):
                                    live_state["percent"] = max(4, int(live_state["percent"]))
                                    live_state["stage"] = "Model katmanları GPU'ya yükleniyor..."
                                    _emit_preview()
                                elif "TextEncode" in ctype or "LoadImage" in ctype or "CLIP" in ctype:
                                    live_state["percent"] = max(7, int(live_state["percent"]))
                                    live_state["stage"] = "Referanslar & prompt kodlanıyor..."
                                    _emit_preview()
                                elif ctype == "KSampler":
                                    live_state["percent"] = max(10, int(live_state["percent"]))
                                    live_state["stage"] = f"Örnekleme başlıyor (0/{live_state['total']})..."
                                    _emit_preview()
                                elif ctype in ("VAEDecode", "SaveImage"):
                                    live_state["percent"] = 97
                                    live_state["stage"] = "Yüksek çözünürlüklü son işleme (VAE decode)..."
                                    _emit_preview()
                        elif et == "progress":
                            val = int(ed.get("value") or 0)
                            mval = max(1, int(ed.get("max") or clamped_steps))
                            live_state["step"] = val
                            live_state["total"] = mval
                            pct = max(10, min(96, round((val * 86) / mval) + 10))
                            live_state["percent"] = pct
                            live_state["stage"] = f"Çiziliyor · Adım {val}/{mval} (%{pct})"
                            _emit_preview()
        except Exception:
            pass

    if preview_cb is not None:
        ws_thread = threading.Thread(target=_ws_listener, daemon=True, name=f"comfy-preview-{client_id}")
        ws_thread.start()
        time.sleep(0.15)

    try:
        with httpx.Client(timeout=20.0) as hc:
            qr = hc.post(f"{base_url}/prompt", json={"prompt": workflow, "client_id": client_id})
            qr.raise_for_status()
            prompt_id = qr.json()["prompt_id"]
            live_state["prompt_id"] = prompt_id

        deadline = time.monotonic() + 300.0
        img_meta: dict[str, Any] | None = None
        while time.monotonic() < deadline:
            if is_cancelled and is_cancelled():
                interrupt_comfyui(base_url)
                raise RuntimeError("Görsel üretimi kullanıcı tarafından durduruldu.")
            with httpx.Client(timeout=5.0) as hc:
                hr = hc.get(f"{base_url}/history/{prompt_id}")
                if hr.status_code == 200:
                    hist = hr.json()
                    entry = hist.get(prompt_id)
                    if entry:
                        status_info = entry.get("status") or {}
                        if status_info.get("status_str") == "error":
                            raise RuntimeError(f"ComfyUI hatası: {status_info.get('messages')}")
                        for node_out in (entry.get("outputs") or {}).values():
                            imgs = node_out.get("images") or []
                            if imgs:
                                img_meta = imgs[0]
                                break
                        if img_meta is not None:
                            break
            if _sleep_cancellable(0.5, is_cancelled):
                interrupt_comfyui(base_url)
                raise RuntimeError("Görsel üretimi kullanıcı tarafından durduruldu.")

        if img_meta is None:
            interrupt_comfyui(base_url)
            raise RuntimeError("ComfyUI görsel üretimi zaman aşımına uğradı.")

        with httpx.Client(timeout=20.0) as hc:
            vr = hc.get(
                f"{base_url}/view",
                params={
                    "filename": img_meta["filename"],
                    "subfolder": img_meta.get("subfolder", ""),
                    "type": img_meta.get("type", "output"),
                },
            )
            vr.raise_for_status()
            raw_bytes = vr.content

        dest = output_dest or (DEFAULT_CAPTURES_DIR / f"gen_{int(time.time())}_{used_seed}.png")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw_bytes)
        if preview_cb:
            preview_cb({"stage": "Görsel hazır", "step": clamped_steps, "total_steps": clamped_steps, "percent": 100, "model": model_label, "aspect": dim_txt, "done": True})
        return dest, raw_bytes
    finally:
        ws_stop.set()
        for wc in ws_conn_holder:
            try:
                wc.close()
            except Exception:
                pass
        if ws_thread is not None and ws_thread.is_alive():
            ws_thread.join(timeout=1.5)
        # Release ComfyUI 6-7GB VRAM immediately so Qwen / OS aren't starved
        free_comfyui_vram(base_url)
