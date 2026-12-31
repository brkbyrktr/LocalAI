"""Pure C++ audio.cpp runtime discovery, package manager, and music generation bridge."""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import threading
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import httpx

from core import paths as core_paths

HF_RESOLVE_BASE = "https://huggingface.co"
AUDIOCPP_RELEASES_API = "https://api.github.com/repos/0xShug0/audio.cpp/releases/latest"
MINIMAX_MUSIC3_REPO = "audio-cpp/MiniMax-Music3-GGUF"

# Authoritative package manifests extracted from MiniMax-Music3-GGUF model_spec.json
MINIMAX_COMMON_FILES: tuple[str, ...] = (
    "config.json",
    "config/language_model.json",
    "config/rvq_depth_decoder.json",
    "config/condition_encoder.json",
    "config/transformer.json",
    "config/vocoder.json",
    "tokenizer/tokenizer.json",
    "tokenizer/tokenizer_config.json",
    "condition_encoder.gguf",
    "vocoder.gguf",
)

AUDIOCPP_KNOWN_PACKAGES: dict[str, dict[str, Any]] = {
    "minimax_music3_q4_0": {
        "id": "minimax_music3_q4_0",
        "family": "minimax_music3",
        "repo": MINIMAX_MUSIC3_REPO,
        "display_name": "MiniMax Music 3 (Q4_0 · Önerilen)",
        "target_dir": "MiniMax-Music3-GGUF",
        "approx_gb": 8.4,
        "recommended": True,
        "files": [
            *MINIMAX_COMMON_FILES,
            "language_model_q4_0.gguf",
            "rvq_depth_decoder_q8_0.gguf",
            "transformer_q4_0.gguf",
        ],
    },
    "minimax_music3_q8_0": {
        "id": "minimax_music3_q8_0",
        "family": "minimax_music3",
        "repo": MINIMAX_MUSIC3_REPO,
        "display_name": "MiniMax Music 3 (Q8_0 · Yüksek Kalite)",
        "target_dir": "MiniMax-Music3-GGUF",
        "approx_gb": 15.8,
        "recommended": False,
        "files": [
            *MINIMAX_COMMON_FILES,
            "language_model_q8_0.gguf",
            "rvq_depth_decoder_q8_0.gguf",
            "transformer_q8_0.gguf",
        ],
    },
    "minimax_music3_bf16": {
        "id": "minimax_music3_bf16",
        "family": "minimax_music3",
        "repo": MINIMAX_MUSIC3_REPO,
        "display_name": "MiniMax Music 3 (BF16 · Tam Hassasiyet)",
        "target_dir": "MiniMax-Music3-GGUF",
        "approx_gb": 28.5,
        "recommended": False,
        "files": [
            *MINIMAX_COMMON_FILES,
            "language_model_bf16.gguf",
            "rvq_depth_decoder_bf16.gguf",
            "transformer_bf16.gguf",
        ],
    },
}

AUDIOCPP_MODEL_PREFIX = "audiocpp:"


def _safe_folder_name(raw: str) -> str:
    clean = str(raw or "").strip()
    if not clean or "/" in clean or "\\" in clean or ".." in clean:
        return ""
    return clean if clean == Path(clean).name else ""


def normalize_audiocpp_id(raw: str | None) -> str:
    val = str(raw or "").strip()
    if not val.startswith(AUDIOCPP_MODEL_PREFIX):
        return ""
    rest = val[len(AUDIOCPP_MODEL_PREFIX):]
    safe = _safe_folder_name(rest)
    return f"{AUDIOCPP_MODEL_PREFIX}{safe}" if safe else ""


def read_audiocpp_gguf_metadata(gguf_path: Path) -> dict[str, Any]:
    """Read key string metadata (architecture, name, family, model_spec.json) from a GGUF file header."""
    out: dict[str, Any] = {}
    if not gguf_path.is_file():
        return out
    sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
    try:
        with gguf_path.open("rb") as fh:
            if fh.read(4) != b"GGUF":
                return out
            hdr = fh.read(20)
            if len(hdr) < 20:
                return out
            ver, _nt, nkv = struct.unpack("<IQQ", hdr)
            if ver < 2 or ver > 10:
                return out

            def _rstr(max_len: int = 262_144) -> str:
                raw_ln = fh.read(8)
                if len(raw_ln) < 8:
                    return ""
                ln = struct.unpack("<Q", raw_ln)[0]
                if ln > max_len:
                    fh.seek(ln, 1)
                    return ""
                return fh.read(ln).decode("utf-8", errors="ignore")

            def _read_or_skip(vtype: int, keep: bool) -> Any:
                if vtype == 8:
                    return _rstr() if keep else _skip_str()
                if vtype in sizes:
                    raw = fh.read(sizes[vtype])
                    if not keep or len(raw) < sizes[vtype]:
                        return None
                    if vtype == 4:
                        return struct.unpack("<I", raw)[0]
                    return None
                if vtype == 9:
                    raw = fh.read(12)
                    if len(raw) < 12:
                        return None
                    at, aln = struct.unpack("<IQ", raw)
                    if at in sizes:
                        fh.seek(sizes[at] * aln, 1)
                    elif at == 8:
                        for _ in range(aln):
                            _skip_str()
                    else:
                        raise ValueError("unsupported array type")
                    return None
                raise ValueError("unsupported value type")

            def _skip_str() -> str:
                raw_ln = fh.read(8)
                if len(raw_ln) < 8:
                    return ""
                ln = struct.unpack("<Q", raw_ln)[0]
                fh.seek(ln, 1)
                return ""

            want = {
                "general.architecture",
                "general.name",
                "audiocpp.model_spec.family",
                "audiocpp.model_spec.json",
            }
            for _ in range(min(nkv, 48)):
                k = _rstr(4096)
                raw_t = fh.read(4)
                if len(raw_t) < 4:
                    break
                vt = struct.unpack("<I", raw_t)[0]
                val = _read_or_skip(vt, k in want)
                if k in want and val is not None:
                    out[k] = val
    except Exception:
        return out

    spec_raw = out.get("audiocpp.model_spec.json")
    if isinstance(spec_raw, str) and spec_raw.strip().startswith("{"):
        try:
            out["model_spec"] = json.loads(spec_raw)
        except Exception:
            pass
    return out


def _detect_runtime_env(exe: Path) -> dict[str, str]:
    env = os.environ.copy()
    path_parts = [str(exe.parent)]
    llama_exe = core_paths.find_llama_server_exe()
    if llama_exe is not None and llama_exe.parent.is_dir():
        path_parts.append(str(llama_exe.parent))
    cur_path = env.get("PATH", "")
    env["PATH"] = os.pathsep.join(path_parts + ([cur_path] if cur_path else []))
    return env


def _detect_backend(exe: Path | None) -> str:
    if exe is None:
        return "cpu"
    d = exe.parent
    if (d / "ggml-cuda.dll").is_file() or (d / "libggml-cuda.so").is_file():
        return "cuda"
    if (d / "ggml-vulkan.dll").is_file() or (d / "libggml-vulkan.so").is_file():
        return "vulkan"
    if (d / "ggml-metal.dylib").is_file():
        return "metal"
    return "cpu"


_VERSION_CACHE: dict[tuple[str, int], str] = {}


def runtime_status() -> dict[str, Any]:
    cli = core_paths.find_audiocpp_cli_exe()
    srv = core_paths.find_audiocpp_server_exe()
    exe = cli or srv
    installed = bool(cli is not None and cli.is_file())
    backend = _detect_backend(exe)
    version = ""
    if installed and cli is not None:
        try:
            cache_key = (str(cli), cli.stat().st_mtime_ns)
        except OSError:
            cache_key = (str(cli), 0)
        if cache_key in _VERSION_CACHE:
            version = _VERSION_CACHE[cache_key]
        else:
            try:
                proc = subprocess.run(
                    [str(cli), "--version"],
                    capture_output=True,
                    text=True,
                    timeout=4.0,
                    env=_detect_runtime_env(cli),
                    creationflags=core_paths.NO_WINDOW_FLAG,
                )
                lines = [ln.strip() for ln in ((proc.stdout or "") + "\n" + (proc.stderr or "")).splitlines() if ln.strip()]
                version = lines[0][:120] if lines else ("kurulu" if proc.returncode == 0 else f"hata ({proc.returncode})")
            except Exception:
                version = "kurulu"
            _VERSION_CACHE[cache_key] = version
    return {
        "installed": installed,
        "cli_path": str(cli) if cli else "",
        "server_path": str(srv) if srv else "",
        "backend": backend,
        "version": version,
    }


def _scan_roots() -> list[Path]:
    roots: list[Path] = []
    for cand in (
        core_paths.MODELS_DIR,
        core_paths.MODELS_DIR / "audiocpp",
        core_paths.DATA_DIR / "audio-models",
    ):
        if cand.is_dir() and cand not in roots:
            roots.append(cand)
    return roots


def _dir_size_gb(path: Path) -> float:
    total = 0
    for f in path.rglob("*"):
        if f.is_file() and not f.name.endswith(".part"):
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return round(total / (1024.0 ** 3), 2)


def _evaluate_package_dir(pkg_dir: Path) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Classify a model folder as either a runnable audio.cpp package or an incomplete one."""
    ggufs = sorted(p for p in pkg_dir.glob("*.gguf") if p.is_file())
    if not ggufs:
        return None, None
    meta: dict[str, Any] = {}
    for g in ggufs:
        m = read_audiocpp_gguf_metadata(g)
        if str(m.get("general.architecture") or "").lower() == "audiocpp":
            meta = m
            if "model_spec" in m:
                break
    if not meta:
        return None, None

    spec = meta.get("model_spec") if isinstance(meta.get("model_spec"), dict) else {}
    family = str(meta.get("audiocpp.model_spec.family") or spec.get("family") or "").strip().lower()
    display = str(spec.get("display_name") or meta.get("general.name") or pkg_dir.name).strip()
    if not family:
        family = re.sub(r"[^a-z0-9_]+", "_", pkg_dir.name.lower()).strip("_") or "generic"

    packages = spec.get("packages") if isinstance(spec.get("packages"), list) else []
    repo = str(((spec.get("package_defaults") or {}).get("download") or {}).get("repo") or "").strip()
    recommended_pkg = str((spec.get("ui") or {}).get("recommended_package") or "").strip()
    caps = spec.get("capabilities") if isinstance(spec.get("capabilities"), dict) else {}

    best_pkg_id = ""
    best_missing: list[str] | None = None
    best_matched_count = -1
    present_names = {p.name for p in ggufs}
    for pkg in packages:
        files = [str(x) for x in (pkg.get("files") or []) if x]
        if not files:
            continue
        missing = [rel for rel in files if not (pkg_dir / rel).is_file()]
        matched_ggufs = sum(1 for rel in files if rel.endswith(".gguf") and Path(rel).name in present_names)
        if not missing:
            best_pkg_id = str(pkg.get("id") or "")
            best_missing = []
            break
        if matched_ggufs > best_matched_count or (
            matched_ggufs == best_matched_count and (best_missing is None or len(missing) < len(best_missing))
        ):
            best_matched_count = matched_ggufs
            best_pkg_id = str(pkg.get("id") or "")
            best_missing = missing

    # Standalone GGUF packages without multi-file manifests run directly when config.json exists or spec omits extra files
    is_complete = (best_missing == []) if packages else True
    if is_complete:
        return {
            "id": f"{AUDIOCPP_MODEL_PREFIX}{pkg_dir.name}",
            "label": f"{display} ({best_pkg_id or pkg_dir.name})" if best_pkg_id else display,
            "path": str(pkg_dir),
            "family": family,
            "package_id": best_pkg_id,
            "size_gb": _dir_size_gb(pkg_dir),
            "available": True,
            "kind": "audiocpp",
            "engine": "audiocpp",
            "capabilities": caps,
        }, None

    return None, {
        "id": pkg_dir.name,
        "label": display,
        "family": family,
        "path": str(pkg_dir),
        "package_id": best_pkg_id or recommended_pkg,
        "repo": repo,
        "recommended_package": recommended_pkg or best_pkg_id,
        "missing_files": best_missing or [],
        "present_files": sorted(present_names),
        "size_gb": _dir_size_gb(pkg_dir),
        "reason": f"{len(best_missing or [])} bileşen eksik ({', '.join((best_missing or [])[:3])}{'...' if len(best_missing or []) > 3 else ''}).",
    }


def discover_audiocpp_models() -> dict[str, Any]:
    """Scan local model directories for complete and incomplete audio.cpp packages."""
    ready_models: list[dict[str, Any]] = []
    incomplete: list[dict[str, Any]] = []
    seen_dirs: set[Path] = set()
    seen_loose: set[Path] = set()
    ready_families: set[str] = set()
    ready_files: set[str] = set()

    for root in _scan_roots():
        # 1) Subdirectories (standard multi-file audio.cpp packages like MiniMax-Music3-GGUF/)
        for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if entry.name.startswith(".") or not entry.is_dir():
                continue
            rp = entry.resolve()
            if rp in seen_dirs:
                continue
            seen_dirs.add(rp)
            ok_rec, inc_rec = _evaluate_package_dir(entry)
            if ok_rec:
                ready_models.append(ok_rec)
                if ok_rec.get("family"):
                    ready_families.add(str(ok_rec["family"]).lower())
                for g in entry.glob("*.gguf"):
                    if g.is_file():
                        ready_files.add(g.name.lower())
            elif inc_rec:
                incomplete.append(inc_rec)

        # 2) Loose audiocpp GGUF files placed directly in models/
        for fp in sorted(root.glob("*.gguf"), key=lambda p: p.name.lower()):
            rfp = fp.resolve()
            if rfp in seen_loose:
                continue
            meta = read_audiocpp_gguf_metadata(fp)
            if str(meta.get("general.architecture") or "").lower() != "audiocpp":
                continue
            seen_loose.add(rfp)
            spec = meta.get("model_spec") if isinstance(meta.get("model_spec"), dict) else {}
            family = str(meta.get("audiocpp.model_spec.family") or spec.get("family") or "audiocpp").strip().lower()
            display = str(spec.get("display_name") or meta.get("general.name") or fp.stem).strip()
            packages = spec.get("packages") if isinstance(spec.get("packages"), list) else []
            repo = str(((spec.get("package_defaults") or {}).get("download") or {}).get("repo") or "").strip()
            recommended_pkg = str((spec.get("ui") or {}).get("recommended_package") or "").strip()

            if packages:
                # Skip loose component GGUFs that are already part of a complete installed package
                if fp.name.lower() in ready_files or family in ready_families:
                    continue
                matched_pkg = None
                for pkg in packages:
                    files = [str(x) for x in (pkg.get("files") or [])]
                    if fp.name in files:
                        matched_pkg = pkg
                        break
                req_files = [str(x) for x in ((matched_pkg or packages[0]).get("files") or [])]
                missing = [rel for rel in req_files if rel != fp.name and not (root / rel).is_file()]
                incomplete.append({
                    "id": fp.stem,
                    "label": f"{fp.name} ({display})",
                    "family": family,
                    "path": str(fp),
                    "package_id": str((matched_pkg or packages[0]).get("id") or ""),
                    "repo": repo,
                    "recommended_package": recommended_pkg,
                    "missing_files": missing,
                    "present_files": [fp.name],
                    "size_gb": round(fp.stat().st_size / (1024.0 ** 3), 2),
                    "reason": (
                        f"Tek başına eksik paket — {len(missing)} yardımcı dosya gerekiyor "
                        f"(config.json, tokenizer, transformer, vocoder vb.)."
                    ),
                })
            else:
                ready_models.append({
                    "id": f"{AUDIOCPP_MODEL_PREFIX}{fp.name}",
                    "label": display,
                    "path": str(fp),
                    "family": family,
                    "package_id": "",
                    "size_gb": round(fp.stat().st_size / (1024.0 ** 3), 2),
                    "available": True,
                    "kind": "audiocpp",
                    "engine": "audiocpp",
                    "capabilities": spec.get("capabilities") if isinstance(spec.get("capabilities"), dict) else {},
                })

    return {
        "runtime": runtime_status(),
        "models": ready_models,
        "incomplete": incomplete,
        "packages": list(AUDIOCPP_KNOWN_PACKAGES.values()),
        "install": INSTALLER.status(),
    }


def _pick_component_gguf(model_dir: Path, prefix: str, preferred_order: tuple[str, ...]) -> str:
    for name in preferred_order:
        if (model_dir / name).is_file():
            return name
    for fp in sorted(model_dir.glob(f"{prefix}*.gguf")):
        if fp.is_file():
            return fp.name
    return ""


def _build_minimax_session_options(model_path: Path) -> list[str]:
    # audio.cpp v0.9.9 requires family-prefixed session keys (e.g. minimax_music3.language_model_gguf=...)
    opts = ["--session-option", "minimax_music3.mem_saver=true"]
    lm_file = _pick_component_gguf(
        model_path,
        "language_model_",
        ("language_model_q4_0.gguf", "language_model_q8_0.gguf", "language_model_bf16.gguf"),
    )
    depth_file = _pick_component_gguf(
        model_path,
        "rvq_depth_decoder_",
        ("rvq_depth_decoder_q8_0.gguf", "rvq_depth_decoder_bf16.gguf", "rvq_depth_decoder_q4_k.gguf"),
    )
    flow_file = _pick_component_gguf(
        model_path,
        "transformer_",
        ("transformer_q4_0.gguf", "transformer_q8_0.gguf", "transformer_bf16.gguf"),
    )
    if lm_file:
        opts.extend(["--session-option", f"minimax_music3.language_model_gguf={lm_file}"])
    if depth_file:
        opts.extend(["--session-option", f"minimax_music3.rvq_depth_decoder_gguf={depth_file}"])
    if flow_file:
        opts.extend(["--session-option", f"minimax_music3.flow_transformer_gguf={flow_file}"])
    return opts


def _resolve_minimax_cli_opts(model_path: Path, clean_lyrics: str, clean_dur: float, clean_steps: int, seed: int) -> list[str]:
    opts = _build_minimax_session_options(model_path)
    # MiniMax Music 3 expects lyrics field (use instrumental cue when omitted)
    opts.extend(["--request-option", f"lyrics={clean_lyrics or '[instrumental]'}"])
    opts.extend(["--request-option", f"duration_sec={clean_dur:.1f}"])
    opts.extend(["--request-option", f"num_inference_steps={clean_steps}"])
    if seed and int(seed) >= 0:
        opts.extend(["--request-option", f"seed={int(seed)}"])
    return opts
def _find_model_record(model_id: str) -> dict[str, Any] | None:
    norm = normalize_audiocpp_id(model_id)
    if not norm:
        return None
    for m in discover_audiocpp_models()["models"]:
        if m.get("id") == norm:
            return m
    return None


def _transcode_to_mp3(wav_path: Path, mp3_path: Path) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not wav_path.is_file():
        return False
    try:
        proc = subprocess.run(
            [ffmpeg, "-y", "-i", str(wav_path), "-codec:a", "libmp3lame", "-qscale:a", "2", str(mp3_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=120,
            creationflags=core_paths.NO_WINDOW_FLAG,
        )
        return proc.returncode == 0 and mp3_path.is_file() and mp3_path.stat().st_size > 0
    except Exception:
        return False


def generate_audiocpp_music(
    *,
    model_id: str,
    prompt: str,
    lyrics: str | None = None,
    duration_seconds: float = 30.0,
    steps: int = 30,
    seed: int = -1,
    audio_format: str = "mp3",
    output_dest: Path | None = None,
    unload_llm_fn: Callable[[], Any] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    status_cb: Callable[[str], None] | None = None,
    preview_cb: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[Path, bytes]:
    """Run local music generation via audio.cpp CLI (CUDA/Vulkan/CPU) with clean VRAM management."""
    rt = runtime_status()
    if not rt["installed"]:
        raise RuntimeError(
            "audio.cpp çalıştırıcısı (`audiocpp_cli`) kurulu değil. "
            f"Lütfen `{core_paths.BIN_DIR / 'audio-cpp'}` klasörüne kurulumu tamamlayın."
        )
    rec = _find_model_record(model_id)
    if rec is None:
        raise RuntimeError(
            f"Seçili audio.cpp modeli eksiksiz bulunamadı ({model_id}). "
            "Model paketinin tüm GGUF/config/tokenizer dosyalarının kurulu olduğundan emin olun."
        )

    if unload_llm_fn is not None:
        if status_cb:
            status_cb("VRAM boşaltılıyor (sohbet modeli pasife alınıyor)...")
        try:
            unload_llm_fn()
        except Exception:
            pass

    cli = Path(rt["cli_path"])
    backend = str(rt.get("backend") or "cpu")
    family = str(rec.get("family") or "minimax_music3")
    model_path = Path(str(rec["path"]))

    out_dir = output_dest.parent if output_dest is not None else (core_paths.CAPTURES_DIR / "generated" / "music")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    uid = uuid.uuid4().hex[:6]
    tmp_wav = out_dir / f".audiocpp_{stamp}_{uid}.wav"

    clean_dur = min(300.0, max(5.0, float(duration_seconds or 30.0)))
    clean_steps = int(min(60, max(8, steps or 30)))
    clean_lyrics = str(lyrics or "").strip()

    cmd = [
        str(cli),
        "--task", "gen",
        "--family", family,
        "--model", str(model_path),
        "--backend", backend,
        "--text", str(prompt or "high quality music track").strip(),
        "--out", str(tmp_wav),
    ]
    if family == "minimax_music3":
        cmd.extend(_resolve_minimax_cli_opts(model_path, clean_lyrics, clean_dur, clean_steps, seed))
    else:
        if clean_lyrics:
            cmd.extend(["--request-option", f"lyrics={clean_lyrics}"])
        cmd.extend(["--request-option", f"duration_sec={clean_dur:.1f}"])

    if status_cb:
        status_cb(f"audio.cpp ({family} · {backend.upper()}) müzik üretiyor (~{clean_dur:.0f} sn)...")
    if preview_cb:
        preview_cb({"stage": f"audio.cpp ({family}) başlatılıyor...", "percent": 5, "done": False})

    env = _detect_runtime_env(cli)
    log_path = core_paths.LOGS_DIR / "audiocpp_last.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("wb") as log_fh:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cli.parent),
            env=env,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            creationflags=core_paths.NO_WINDOW_FLAG,
            start_new_session=(os.name != "nt"),
        )
        deadline = time.monotonic() + 900.0
        try:
            while proc.poll() is None:
                if is_cancelled and is_cancelled():
                    core_paths.kill_process_tree(proc.pid)
                    tmp_wav.unlink(missing_ok=True)
                    raise RuntimeError("Müzik üretimi kullanıcı tarafından durduruldu.")
                if time.monotonic() > deadline:
                    core_paths.kill_process_tree(proc.pid)
                    tmp_wav.unlink(missing_ok=True)
                    raise RuntimeError("audio.cpp üretimi zaman aşımına uğradı (900 sn).")
                time.sleep(0.4)
        except Exception:
            if proc.poll() is None:
                core_paths.kill_process_tree(proc.pid)
            raise

    if proc.returncode != 0 or not tmp_wav.is_file() or tmp_wav.stat().st_size == 0:
        tail = ""
        try:
            tail = log_path.read_text(encoding="utf-8", errors="ignore")[-400:].strip()
        except Exception:
            pass
        tmp_wav.unlink(missing_ok=True)
        raise RuntimeError(f"audio.cpp üretim hatası (kod {proc.returncode}): {tail or 'çıktı dosyası oluşmadı'}")

    if preview_cb:
        preview_cb({"stage": "Ses dosyası hazırlanıyor...", "percent": 94, "done": False})

    want_mp3 = str(audio_format or "mp3").lower() == "mp3"
    if output_dest is not None:
        final_path = output_dest
    else:
        final_path = out_dir / f"music_{stamp}_{uid[:4]}.{'mp3' if want_mp3 else 'wav'}"

    if final_path.suffix.lower() == ".mp3" and _transcode_to_mp3(tmp_wav, final_path):
        tmp_wav.unlink(missing_ok=True)
    else:
        if final_path.suffix.lower() != ".wav" and output_dest is None:
            final_path = out_dir / f"music_{stamp}_{uid[:4]}.wav"
        shutil.move(str(tmp_wav), str(final_path))

    raw = final_path.read_bytes()
    if status_cb:
        status_cb(f"Müzik hazır ({len(raw)//1024} KB · audio.cpp) -> {final_path.name}")
    if preview_cb:
        preview_cb({"stage": "Tamamlandı", "percent": 100, "done": True, "path": str(final_path)})
    return final_path, raw


@dataclass
class _InstallJob:
    active: bool = False
    package_id: str = ""
    stage: str = "idle"
    current_file: str = ""
    file_index: int = 0
    file_count: int = 0
    downloaded_bytes: int = 0
    total_bytes: int = 0
    downloaded_package_bytes: int = 0
    total_package_bytes: int = 0
    speed_bps: float = 0.0
    eta_seconds: int = 0
    percent: float = 0.0
    error: str = ""
    cancel_event: threading.Event = field(default_factory=threading.Event)


class AudioCppPackageInstaller:
    """Opt-in resumable downloader for audio.cpp multi-file GGUF music packages with real byte progress."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._job = _InstallJob()
        self._thread: threading.Thread | None = None

    def status(self) -> dict[str, Any]:
        with self._lock:
            j = self._job
            return {
                "active": j.active,
                "package_id": j.package_id,
                "stage": j.stage,
                "current_file": j.current_file,
                "file_index": j.file_index,
                "file_count": j.file_count,
                "downloaded_bytes": j.downloaded_bytes,
                "total_bytes": j.total_bytes,
                "downloaded_package_bytes": j.downloaded_package_bytes,
                "total_package_bytes": j.total_package_bytes,
                "speed_bps": round(j.speed_bps, 1),
                "eta_seconds": j.eta_seconds,
                "percent": j.percent,
                "error": j.error,
            }

    def cancel(self) -> bool:
        with self._lock:
            if not self._job.active:
                return False
            self._job.cancel_event.set()
            self._job.stage = "cancelling"
            return True

    def start(self, package_id: str = "minimax_music3_q4_0") -> dict[str, Any]:
        pkg = AUDIOCPP_KNOWN_PACKAGES.get(str(package_id or "").strip())
        if pkg is None:
            raise ValueError(f"Bilinmeyen audio.cpp paketi: {package_id}")
        with self._lock:
            if self._job.active:
                raise RuntimeError("Zaten devam eden bir audio.cpp indirmesi var.")
            self._job = _InstallJob(
                active=True,
                package_id=pkg["id"],
                stage="scanning",
                file_count=len(pkg["files"]),
            )
            ev = self._job.cancel_event
        t = threading.Thread(target=self._run, args=(pkg, ev), daemon=True, name="audiocpp-dl")
        self._thread = t
        t.start()
        return self.status()

    @staticmethod
    def _file_url(repo: str, rel: str) -> str:
        return f"{HF_RESOLVE_BASE}/{urllib.parse.quote(repo, safe='/')}/resolve/main/{urllib.parse.quote(rel, safe='/')}"

    @staticmethod
    def _calc_percent(done_pkg: int, total_pkg: int, idx: int, count: int, file_frac: float) -> float:
        if total_pkg > 0:
            return round(min(100.0, max(0.0, (done_pkg / total_pkg) * 100.0)), 1)
        return round(min(100.0, (((idx - 1) + file_frac) / max(1, count)) * 100.0), 1)

    def _probe_package_sizes(self, hc: httpx.Client, repo: str, target_dir: Path, files: list[str], cancel_ev: threading.Event) -> list[int]:
        sizes: list[int] = []
        for rel in files:
            if cancel_ev.is_set():
                raise RuntimeError("İndirme iptal edildi.")
            dest = target_dir / rel
            if not dest.is_file() and rel.endswith(".gguf"):
                loose = core_paths.MODELS_DIR / Path(rel).name
                if loose.is_file():
                    sizes.append(loose.stat().st_size)
                    continue
            if dest.is_file() and dest.stat().st_size > 0:
                sizes.append(dest.stat().st_size)
                continue
            sz = 0
            try:
                hr = hc.head(self._file_url(repo, rel), timeout=15.0)
                if hr.status_code < 400:
                    sz = int(hr.headers.get("content-length") or 0)
            except Exception:
                sz = 0
            sizes.append(sz)
        return sizes

    def _run(self, pkg: dict[str, Any], cancel_ev: threading.Event) -> None:
        target_dir = core_paths.MODELS_DIR / pkg["target_dir"]
        target_dir.mkdir(parents=True, exist_ok=True)
        repo = pkg["repo"]
        files: list[str] = list(pkg["files"])
        try:
            with httpx.Client(timeout=httpx.Timeout(60.0, connect=20.0), follow_redirects=True) as hc:
                file_sizes = self._probe_package_sizes(hc, repo, target_dir, files, cancel_ev)
                total_pkg_bytes = sum(file_sizes)
                done_before_file = 0
                session_start_t = time.monotonic()
                session_new_bytes = 0
                with self._lock:
                    self._job.total_package_bytes = total_pkg_bytes

                for idx, rel in enumerate(files, start=1):
                    if cancel_ev.is_set():
                        raise RuntimeError("İndirme iptal edildi.")
                    dest = target_dir / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    # Zero-copy reuse of matching component GGUF already sitting directly in models/
                    if not dest.is_file() and rel.endswith(".gguf"):
                        loose = core_paths.MODELS_DIR / Path(rel).name
                        if loose.is_file():
                            try:
                                os.link(str(loose), str(dest))
                            except OSError:
                                shutil.copy2(str(loose), str(dest))
                    if dest.is_file() and dest.stat().st_size > 0:
                        fsize = dest.stat().st_size
                        if file_sizes[idx - 1] == 0:
                            file_sizes[idx - 1] = fsize
                            total_pkg_bytes = sum(file_sizes)
                        done_before_file += fsize
                        with self._lock:
                            self._job.file_index = idx
                            self._job.current_file = rel
                            self._job.total_package_bytes = total_pkg_bytes
                            self._job.downloaded_package_bytes = done_before_file
                            self._job.percent = self._calc_percent(done_before_file, total_pkg_bytes, idx, len(files), 1.0)
                        continue
                    part = dest.with_name(dest.name + ".part")
                    resume_at = part.stat().st_size if part.is_file() else 0
                    headers = {"Range": f"bytes={resume_at}-"} if resume_at > 0 else {}
                    url = self._file_url(repo, rel)
                    with self._lock:
                        self._job.stage = "downloading"
                        self._job.file_index = idx
                        self._job.current_file = rel
                    with hc.stream("GET", url, headers=headers) as resp:
                        if resp.status_code == 416 and resume_at > 0:
                            part.replace(dest)
                            fsize = dest.stat().st_size
                            done_before_file += fsize
                            continue
                        resp.raise_for_status()
                        if resp.status_code == 200:
                            resume_at = 0
                        content_len = int(resp.headers.get("content-length") or 0)
                        total_file = (resume_at + content_len) if content_len > 0 else file_sizes[idx - 1]
                        if total_file > file_sizes[idx - 1]:
                            file_sizes[idx - 1] = total_file
                            total_pkg_bytes = sum(file_sizes)
                        got = resume_at
                        mode = "ab" if resume_at > 0 and resp.status_code == 206 else "wb"
                        with self._lock:
                            self._job.downloaded_bytes = got
                            self._job.total_bytes = total_file
                            self._job.total_package_bytes = total_pkg_bytes
                            self._job.downloaded_package_bytes = done_before_file + got
                            self._job.percent = self._calc_percent(
                                done_before_file + got, total_pkg_bytes, idx, len(files),
                                (got / total_file) if total_file > 0 else 0.0,
                            )
                        with part.open(mode) as fh:
                            for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                                if cancel_ev.is_set():
                                    raise RuntimeError("İndirme iptal edildi.")
                                fh.write(chunk)
                                n = len(chunk)
                                got += n
                                session_new_bytes += n
                                elapsed = max(0.001, time.monotonic() - session_start_t)
                                spd = session_new_bytes / elapsed
                                done_pkg = done_before_file + got
                                rem = max(0, total_pkg_bytes - done_pkg)
                                eta = int(rem / spd) if (spd > 1024 and total_pkg_bytes > 0) else 0
                                with self._lock:
                                    self._job.downloaded_bytes = got
                                    self._job.downloaded_package_bytes = done_pkg
                                    self._job.speed_bps = spd
                                    self._job.eta_seconds = eta
                                    file_frac = (got / total_file) if total_file > 0 else 0.0
                                    self._job.percent = self._calc_percent(done_pkg, total_pkg_bytes, idx, len(files), file_frac)
                    part.replace(dest)
                    done_before_file += dest.stat().st_size
            with self._lock:
                self._job.active = False
                self._job.stage = "completed"
                self._job.downloaded_package_bytes = max(self._job.total_package_bytes, done_before_file)
                self._job.total_package_bytes = max(self._job.total_package_bytes, done_before_file)
                self._job.percent = 100.0
                self._job.eta_seconds = 0
                self._job.current_file = ""
        except Exception as exc:
            with self._lock:
                self._job.active = False
                self._job.stage = "cancelled" if cancel_ev.is_set() else "error"
                self._job.error = str(exc)


INSTALLER = AudioCppPackageInstaller()
