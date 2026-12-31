"""In-app HuggingFace GGUF Model Hub, resumable downloader, and automatic preset manager."""

from __future__ import annotations

import configparser
import io
import re
import struct
import threading
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import httpx

from core import hardware_profiler as hp, paths as core_paths

HF_API_BASE = "https://huggingface.co/api/models"
HF_RESOLVE_BASE = "https://huggingface.co"

SHARD_RE = re.compile(r"^(?P<base>.+)-(?P<idx>\d{5})-of-(?P<total>\d{5})\.gguf$", re.IGNORECASE)
QUANT_RE = re.compile(r"(IQ[1-4]_[A-Z_]+|Q[2-8]_[A-Z0-9_]+|BF16|F16|F32)", re.IGNORECASE)

CURATED_RECOMMENDATIONS: list[dict[str, Any]] = [
    {
        "repo_id": "unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF",
        "title": "Qwen3 Coder 30B-A3B (MoE)",
        "category": "coding",
        "desc": "Kod yazımı ve ajan araç kullanımında yüksek hız/zeka oranı (3B aktif MoE).",
        "is_moe": True,
    },
    {
        "repo_id": "bartowski/Qwen2.5-Coder-7B-Instruct-GGUF",
        "title": "Qwen2.5 Coder 7B",
        "category": "coding",
        "desc": "8 GB VRAM ve altı sistemlerde tam GPU hızında çalışan kod modeli.",
        "is_moe": False,
    },
    {
        "repo_id": "unsloth/Qwen2.5-VL-7B-Instruct-GGUF",
        "title": "Qwen2.5 VL 7B (Vision)",
        "category": "vision",
        "desc": "Ekran görüntüsü ve görsel analiz destekli kompakt multimodal model.",
        "is_moe": False,
    },
    {
        "repo_id": "unsloth/gemma-3-12b-it-GGUF",
        "title": "Gemma 3 12B (Vision)",
        "category": "vision",
        "desc": "Güçlü çok dilli (Türkçe dahil) ve görsel destekli dengeli model.",
        "is_moe": False,
    },
    {
        "repo_id": "bartowski/DeepSeek-R1-Distill-Qwen-14B-GGUF",
        "title": "DeepSeek R1 Distill 14B",
        "category": "reasoning",
        "desc": "Adım adım mantık yürütme ve zor hata ayıklama için ideal.",
        "is_moe": False,
    },
    {
        "repo_id": "bartowski/Llama-3.2-3B-Instruct-GGUF",
        "title": "Llama 3.2 3B (Ultra Hızlı)",
        "category": "fast",
        "desc": "CPU veya düşük RAM/VRAM makinelerde bile akıcı çalışan hafif model.",
        "is_moe": False,
    },
]


def _slug_model_id(name: str) -> str:
    clean = re.sub(r"\.gguf$", "", str(name or ""), flags=re.IGNORECASE)
    clean = re.sub(r"-\d{5}-of-\d{5}$", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"[^a-zA-Z0-9._-]+", "-", clean).strip("-").lower()
    return clean[:64] or "local-model"


def group_gguf_files(siblings: list[dict[str, Any]], hw: dict[str, Any] | None = None, *, is_moe: bool = False) -> dict[str, Any]:
    """Group multi-part GGUF shards into single variants, pair mmproj files, and compute fit badges."""
    hardware = hw or hp.profile_hardware()
    mmproj_files: list[dict[str, Any]] = []
    shard_groups: dict[str, list[dict[str, Any]]] = {}
    singles: list[dict[str, Any]] = []

    for item in siblings:
        fname = str(item.get("rfilename") or item.get("path") or "")
        size = int(item.get("size") or 0)
        if not fname.lower().endswith(".gguf"):
            continue
        if "mmproj" in fname.lower():
            mmproj_files.append({"filename": fname, "size_bytes": size})
            continue
        m = SHARD_RE.match(fname)
        if m:
            shard_groups.setdefault(m.group("base"), []).append({"filename": fname, "size_bytes": size})
        else:
            singles.append({"filename": fname, "size_bytes": size})

    best_mmproj = sorted(mmproj_files, key=lambda x: x["size_bytes"])[0] if mmproj_files else None
    mm_bytes = int(best_mmproj["size_bytes"]) if best_mmproj else 0

    variants: list[dict[str, Any]] = []
    for base, parts in shard_groups.items():
        parts_sorted = sorted(parts, key=lambda x: x["filename"])
        total_bytes = sum(p["size_bytes"] for p in parts_sorted)
        qm = QUANT_RE.search(base)
        fit = hp.estimate_model_fit(total_bytes, hardware, mmproj_bytes=mm_bytes, is_moe=is_moe)
        variants.append({
            "id": _slug_model_id(base),
            "label": base,
            "quant": qm.group(1).upper() if qm else "GGUF",
            "files": [p["filename"] for p in parts_sorted],
            "total_bytes": total_bytes,
            "mmproj": best_mmproj["filename"] if best_mmproj else "",
            "mmproj_bytes": mm_bytes,
            "fit": fit,
        })

    for s in singles:
        fname = s["filename"]
        total_bytes = s["size_bytes"]
        qm = QUANT_RE.search(fname)
        fit = hp.estimate_model_fit(total_bytes, hardware, mmproj_bytes=mm_bytes, is_moe=is_moe)
        variants.append({
            "id": _slug_model_id(fname),
            "label": re.sub(r"\.gguf$", "", fname, flags=re.IGNORECASE),
            "quant": qm.group(1).upper() if qm else "GGUF",
            "files": [fname],
            "total_bytes": total_bytes,
            "mmproj": best_mmproj["filename"] if best_mmproj else "",
            "mmproj_bytes": mm_bytes,
            "fit": fit,
        })

    rank = {"full_gpu": 0, "hybrid_offload": 1, "cpu_only": 2, "incompatible": 3}
    variants.sort(key=lambda v: (rank.get(v["fit"]["fit_level"], 9), v["total_bytes"]))
    return {
        "variants": variants,
        "mmproj_files": mmproj_files,
        "has_vision": bool(best_mmproj),
    }


def search_huggingface_gguf(query: str = "", *, category: str = "", limit: int = 18) -> list[dict[str, Any]]:
    q = str(query or "").strip()
    if not q and category:
        cat_map = {
            "coding": "coder",
            "vision": "vl",
            "reasoning": "r1",
            "fast": "3b",
            "music": "music",
        }
        q = cat_map.get(category.lower(), "")

    params = {
        "filter": "gguf",
        "sort": "downloads",
        "direction": "-1",
        "limit": str(max(1, min(40, limit))),
    }
    if q:
        params["search"] = q

    with httpx.Client(timeout=15.0, headers={"User-Agent": "LocalAI-Studio"}) as hc:
        r = hc.get(HF_API_BASE, params=params)
        r.raise_for_status()
        items = r.json()

    results: list[dict[str, Any]] = []
    for item in items if isinstance(items, list) else []:
        rid = str(item.get("id") or "")
        if not rid:
            continue
        tags = [str(t) for t in (item.get("tags") or [])]
        low = (rid + " " + " ".join(tags)).lower()
        results.append({
            "repo_id": rid,
            "downloads": int(item.get("downloads") or 0),
            "likes": int(item.get("likes") or 0),
            "has_vision": any(k in low for k in ("vl", "vision", "llava", "mmproj", "multimodal")),
            "is_moe": any(k in low for k in ("a3b", "moe", "8x7b", "a22b")),
            "updated_at": str(item.get("lastModified") or "")[:10],
        })
    return results


def inspect_hf_repo(repo_id: str, hw: dict[str, Any] | None = None) -> dict[str, Any]:
    rid = str(repo_id or "").strip().strip("/")
    if "/" not in rid:
        raise ValueError("Geçerli HuggingFace repo adı bekleniyor (örn. 'owner/repo').")
    url = f"{HF_API_BASE}/{rid}?blobs=true"
    with httpx.Client(timeout=15.0, headers={"User-Agent": "LocalAI-Studio"}) as hc:
        r = hc.get(url)
        r.raise_for_status()
        data = r.json()

    low = rid.lower()
    is_moe = any(k in low for k in ("a3b", "moe", "8x7b", "a22b"))
    grouped = group_gguf_files(data.get("siblings") or [], hw=hw, is_moe=is_moe)
    return {
        "repo_id": rid,
        "downloads": int(data.get("downloads") or 0),
        "likes": int(data.get("likes") or 0),
        "is_moe": is_moe,
        **grouped,
    }


_NON_CHAT_ARCH_TOKENS = (
    "audiocpp", "audio", "music", "whisper", "clip", "mmproj",
    "stable-diffusion", "flux", "acestep", "codec", "vocoder", "tts",
)


def read_gguf_metadata(gguf_path: Path) -> dict[str, Any]:
    """Read core metadata (architecture + native context_length) from a GGUF header safely in <1 ms."""
    meta: dict[str, Any] = {"architecture": "", "context_length": 0}
    if not gguf_path.is_file():
        return meta
    try:
        with gguf_path.open("rb") as fh:
            magic = fh.read(4)
            if magic != b"GGUF":
                return meta
            hdr = fh.read(20)
            if len(hdr) < 20:
                return meta
            ver = struct.unpack("<I", hdr[0:4])[0]
            if ver < 2 or ver > 10:
                return meta
            nkv = struct.unpack("<Q", hdr[12:20])[0]

            def _rstr() -> str:
                raw_ln = fh.read(8)
                if len(raw_ln) < 8:
                    return ""
                ln = struct.unpack("<Q", raw_ln)[0]
                if ln > 4096:
                    raise ValueError("str too long")
                return fh.read(ln).decode("utf-8", errors="ignore")

            sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
            int_fmts = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 10: "<Q", 11: "<q"}

            def _read_val(vtype: int) -> Any:
                if vtype == 8:
                    return _rstr()
                if vtype in int_fmts:
                    fmt = int_fmts[vtype]
                    raw = fh.read(struct.calcsize(fmt))
                    return int(struct.unpack(fmt, raw)[0]) if len(raw) == struct.calcsize(fmt) else None
                if vtype in sizes:
                    fh.seek(sizes[vtype], 1)
                    return None
                if vtype == 9:
                    raw = fh.read(12)
                    if len(raw) < 12:
                        return None
                    at, aln = struct.unpack("<IQ", raw)
                    if at in sizes:
                        fh.seek(sizes[at] * aln, 1)
                    elif at == 8 and aln <= 256:
                        for _ in range(aln):
                            _rstr()
                    else:
                        raise ValueError("unsupported array")
                    return None
                raise ValueError("unsupported type")

            for _ in range(min(nkv, 96)):
                k = _rstr()
                raw_t = fh.read(4)
                if len(raw_t) < 4:
                    break
                vt = struct.unpack("<I", raw_t)[0]
                val = _read_val(vt)
                if k == "general.architecture" and isinstance(val, str) and val.strip():
                    meta["architecture"] = val.strip().lower()
                elif (k == "general.context_length" or k.endswith(".context_length")) and isinstance(val, int) and 512 <= val <= 20_000_000:
                    meta["context_length"] = val
                if meta["architecture"] and meta["context_length"]:
                    break
    except Exception:
        return meta
    return meta


def read_gguf_architecture(gguf_path: Path) -> str:
    """Read general.architecture from a GGUF header safely in <1 ms; returns '' on invalid/non-GGUF files."""
    return str(read_gguf_metadata(gguf_path).get("architecture") or "")


def read_gguf_context_length(gguf_path: Path) -> int:
    """Read native model context_length from a GGUF header safely in <1 ms; returns 0 if unavailable."""
    return int(read_gguf_metadata(gguf_path).get("context_length") or 0)


def is_non_chat_gguf(gguf_path: Path) -> tuple[bool, str]:
    """Detect non-LLM GGUF files (e.g. audiocpp/MiniMax-Music, whisper, clip) unsuitable for llama-server chat."""
    arch = read_gguf_architecture(gguf_path)
    if not arch:
        return False, ""
    if any(tok in arch for tok in _NON_CHAT_ARCH_TOKENS):
        return True, arch
    return False, arch


def upsert_preset_entry(
    model_id: str,
    model_path: Path,
    preset_params: dict[str, Any],
    *,
    mmproj_path: Path | None = None,
    preset_file: Path | None = None,
) -> Path:
    """Safely add or update a model section inside models-preset.ini without dropping other models."""
    pf = preset_file or core_paths.PRESET_FILE
    cp = configparser.ConfigParser()
    cp.optionxform = str  # preserve exact kebab-case keys
    if pf.is_file():
        cp.read(str(pf), encoding="utf-8")
    if not cp.has_section("*"):
        cp.add_section("*")
        cp.set("*", "n-gpu-layers", "99")
        cp.set("*", "flash-attn", "on")
        cp.set("*", "jinja", "true")

    sec = model_id
    if not cp.has_section(sec):
        cp.add_section(sec)
    cp.set(sec, "model", str(model_path))
    if mmproj_path is not None and mmproj_path.is_file():
        cp.set(sec, "mmproj", str(mmproj_path))
    for k, v in preset_params.items():
        if v is None or v == "":
            continue
        cp.set(sec, str(k), str(v))
    cp.set(sec, "temp", str(preset_params.get("temp", "0.6")))

    import io
    buf = io.StringIO()
    cp.write(buf)
    core_paths.atomic_write_text(pf, buf.getvalue(), encoding="utf-8")
    return pf


def list_installed_models(models_dir: Path | None = None, preset_file: Path | None = None) -> list[dict[str, Any]]:
    mdir = models_dir or core_paths.MODELS_DIR
    pf = preset_file or core_paths.PRESET_FILE
    presets: dict[str, dict[str, str]] = {}
    default_ctx = 32768
    has_default_ctx = False
    if pf.is_file():
        cp = configparser.ConfigParser()
        cp.optionxform = str
        cp.read(str(pf), encoding="utf-8")
        if cp.has_section("*"):
            raw_def = str(cp.get("*", "ctx-size", fallback="") or "").strip()
            if raw_def.isdigit():
                default_ctx = int(raw_def)
                has_default_ctx = True
        for sec in cp.sections():
            if sec != "*":
                presets[sec] = dict(cp.items(sec))

    items: list[dict[str, Any]] = []
    if not mdir.is_dir():
        return items
    seen_files: set[str] = set()
    for mid, kv in presets.items():
        mp = Path(kv.get("model", ""))
        if not mp.is_file():
            continue
        is_non_chat, _arch = is_non_chat_gguf(mp)
        if is_non_chat:
            seen_files.add(mp.name)
            continue
        size = mp.stat().st_size
        seen_files.add(mp.name)
        m = SHARD_RE.match(mp.name)
        if m:
            for sib in mdir.glob(f"{m.group('base')}-*-of-{m.group('total')}.gguf"):
                if sib.name != mp.name:
                    size += sib.stat().st_size
                    seen_files.add(sib.name)
        raw_ctx = kv.get("ctx-size")
        gguf_ctx = read_gguf_context_length(mp)
        eff_ctx = int(raw_ctx) if (raw_ctx and str(raw_ctx).strip().isdigit()) else (default_ctx if has_default_ctx else (gguf_ctx or 32768))
        items.append({
            "id": mid,
            "path": str(mp),
            "mmproj": kv.get("mmproj", ""),
            "size_gb": round(size / (1024.0 ** 3), 2),
            "vision": bool(kv.get("mmproj")),
            "ctx_size": eff_ctx,
            "train_ctx": gguf_ctx,
            "in_preset": True,
        })
    for fp in sorted(mdir.glob("*.gguf")):
        if fp.name in seen_files or "mmproj" in fp.name.lower():
            continue
        is_non_chat, _arch = is_non_chat_gguf(fp)
        if is_non_chat:
            continue
        gguf_ctx = read_gguf_context_length(fp)
        items.append({
            "id": _slug_model_id(fp.name),
            "path": str(fp),
            "mmproj": "",
            "size_gb": round(fp.stat().st_size / (1024.0 ** 3), 2),
            "vision": False,
            "ctx_size": default_ctx if has_default_ctx else (gguf_ctx or 32768),
            "train_ctx": gguf_ctx,
            "in_preset": False,
        })
    return items


@dataclass
class DownloadJob:
    job_id: str
    repo_id: str
    model_id: str
    files: list[str]
    preset_params: dict[str, Any]
    mmproj: str = ""
    total_bytes: int = 0
    downloaded_bytes: int = 0
    speed_mb_s: float = 0.0
    status: str = "queued"  # queued, downloading, paused, completed, cancelled, error
    error: str = ""
    created_at: float = field(default_factory=time.time)
    _pause_event: threading.Event = field(default_factory=threading.Event, repr=False)
    _cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self) -> dict[str, Any]:
        pct = round((self.downloaded_bytes / self.total_bytes) * 100.0, 1) if self.total_bytes > 0 else 0.0
        return {
            "job_id": self.job_id,
            "repo_id": self.repo_id,
            "model_id": self.model_id,
            "files": list(self.files),
            "mmproj": self.mmproj,
            "total_bytes": self.total_bytes,
            "downloaded_bytes": self.downloaded_bytes,
            "percent": min(100.0, pct),
            "speed_mb_s": round(self.speed_mb_s, 2),
            "status": self.status,
            "error": self.error,
        }


class DownloadManager:
    """Resumable HTTP Range downloader for HuggingFace GGUF files + automatic preset registration."""

    def __init__(
        self,
        *,
        models_dir: Path | None = None,
        preset_file: Path | None = None,
        on_update: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.models_dir = models_dir or core_paths.MODELS_DIR
        self.preset_file = preset_file or core_paths.PRESET_FILE
        self.on_update = on_update
        self._lock = threading.Lock()
        self._jobs: dict[str, DownloadJob] = {}

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return [j.to_dict() for j in self._jobs.values()]

    def start_download(
        self,
        *,
        repo_id: str,
        model_id: str,
        files: list[str],
        mmproj: str = "",
        total_bytes: int = 0,
        preset_params: dict[str, Any] | None = None,
        url_builder: Callable[[str, str], str] | None = None,
    ) -> DownloadJob:
        self.models_dir.mkdir(parents=True, exist_ok=True)
        jid = f"dl_{uuid.uuid4().hex[:8]}"
        job = DownloadJob(
            job_id=jid,
            repo_id=repo_id,
            model_id=model_id,
            files=list(files),
            mmproj=mmproj,
            total_bytes=total_bytes,
            preset_params=dict(preset_params or {}),
        )
        with self._lock:
            self._jobs[jid] = job
        t = threading.Thread(target=self._run_job, args=(job, url_builder), daemon=True, name=f"hf-{jid}")
        t.start()
        return job

    def pause(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            job._pause_event.set()
            job.status = "paused"
            self._emit(job)
            return True

    def resume(self, job_id: str, url_builder: Callable[[str, str], str] | None = None) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status not in ("paused", "error"):
                return False
            job._pause_event.clear()
            job._cancel_event.clear()
            job.status = "downloading"
            job.error = ""
            self._emit(job)
        threading.Thread(target=self._run_job, args=(job, url_builder), daemon=True).start()
        return True

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            job._cancel_event.set()
            job.status = "cancelled"
            self._emit(job)
            return True

    def _emit(self, job: DownloadJob) -> None:
        if self.on_update:
            try:
                self.on_update(job.to_dict())
            except Exception:
                pass

    def _build_url(self, repo_id: str, filename: str, url_builder: Callable[[str, str], str] | None) -> str:
        if url_builder is not None:
            return url_builder(repo_id, filename)
        enc_file = urllib.parse.quote(filename, safe="/")
        return f"{HF_RESOLVE_BASE}/{repo_id}/resolve/main/{enc_file}?download=true"

    def _run_job(self, job: DownloadJob, url_builder: Callable[[str, str], str] | None) -> None:
        all_files = list(job.files) + ([job.mmproj] if job.mmproj and job.mmproj not in job.files else [])
        job.status = "downloading"
        self._emit(job)

        try:
            with httpx.Client(timeout=httpx.Timeout(60.0, connect=15.0), follow_redirects=True) as hc:
                for fname in all_files:
                    if job._cancel_event.is_set() or job._pause_event.is_set():
                        return
                    dest = self.models_dir / Path(fname).name
                    if dest.is_file() and dest.stat().st_size > 0:
                        continue
                    part = dest.with_name(dest.name + ".part")
                    existing = part.stat().st_size if part.is_file() else 0
                    headers = {"Range": f"bytes={existing}-"} if existing > 0 else {}
                    url = self._build_url(job.repo_id, fname, url_builder)

                    t_prev = time.monotonic()
                    bytes_prev = job.downloaded_bytes
                    with hc.stream("GET", url, headers=headers) as r:
                        if r.status_code == 416:
                            part.replace(dest)
                            continue
                        r.raise_for_status()
                        if existing > 0 and r.status_code == 200:
                            # Server ignored Range; restart cleanly
                            existing = 0
                        mode = "ab" if (existing > 0 and r.status_code == 206) else "wb"
                        if job.total_bytes <= 0:
                            cl = int(r.headers.get("content-length") or 0)
                            if cl > 0:
                                job.total_bytes = existing + cl
                        with part.open(mode) as fp:
                            for chunk in r.iter_bytes(chunk_size=1024 * 256):
                                if job._cancel_event.is_set():
                                    job.status = "cancelled"
                                    self._emit(job)
                                    fp.close()
                                    part.unlink(missing_ok=True)
                                    return
                                if job._pause_event.is_set():
                                    job.status = "paused"
                                    self._emit(job)
                                    return
                                fp.write(chunk)
                                now = time.monotonic()
                                job.downloaded_bytes = sum(
                                    (self.models_dir / Path(f).name).stat().st_size
                                    for f in all_files if (self.models_dir / Path(f).name).is_file()
                                ) + sum(
                                    (self.models_dir / (Path(f).name + ".part")).stat().st_size
                                    for f in all_files if (self.models_dir / (Path(f).name + ".part")).is_file()
                                )
                                if (now - t_prev) >= 0.35:
                                    delta_b = max(0, job.downloaded_bytes - bytes_prev)
                                    job.speed_mb_s = (delta_b / (1024.0 ** 2)) / max(0.05, now - t_prev)
                                    t_prev = now
                                    bytes_prev = job.downloaded_bytes
                                    self._emit(job)
                    part.replace(dest)

            primary_path = self.models_dir / Path(job.files[0]).name
            mm_path = (self.models_dir / Path(job.mmproj).name) if job.mmproj else None
            non_chat, arch = is_non_chat_gguf(primary_path)
            if non_chat:
                job.error = f"Uyarı: '{arch}' mimarisi sohbet modeli değildir; models-preset.ini dosyasına eklenmedi."
            else:
                upsert_preset_entry(job.model_id, primary_path, job.preset_params, mmproj_path=mm_path, preset_file=self.preset_file)
            job.downloaded_bytes = max(job.total_bytes, job.downloaded_bytes)
            job.total_bytes = job.downloaded_bytes
            job.speed_mb_s = 0.0
            job.status = "completed"
            self._emit(job)
        except Exception as exc:
            job.status = "error"
            job.error = str(exc)[:300]
            self._emit(job)
