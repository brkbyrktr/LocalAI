"""Ultra-fast 0-VRAM Windows WinRT Turkish/English Screen OCR giving text-only LLMs pixel coordinates."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import threading
from typing import Any

from core import paths as core_paths

_OCR_ENGINE_LOCK = threading.Lock()
_OCR_ENGINE_CACHE: Any = None
_OCR_ENGINE_TRIED = False


def _get_winrt_ocr_engine() -> Any:
    global _OCR_ENGINE_CACHE, _OCR_ENGINE_TRIED
    with _OCR_ENGINE_LOCK:
        if _OCR_ENGINE_TRIED:
            return _OCR_ENGINE_CACHE
        _OCR_ENGINE_TRIED = True
    from winrt.windows.globalization import Language  # type: ignore[import-not-found]
    from winrt.windows.media.ocr import OcrEngine  # type: ignore[import-not-found]

    engine = None
    for lang_tag in ("tr", "en-US"):
        try:
            lang = Language(lang_tag)
            if OcrEngine.is_language_supported(lang):
                engine = OcrEngine.try_create_from_language(lang)
                if engine is not None:
                    break
        except Exception:
            continue
    if engine is None:
        engine = OcrEngine.try_create_from_user_profile_languages()
    with _OCR_ENGINE_LOCK:
        _OCR_ENGINE_CACHE = engine
    return engine


async def _winrt_ocr_file(image_path: str) -> list[dict[str, Any]]:
    from winrt.windows.graphics.imaging import BitmapDecoder  # type: ignore[import-not-found]
    from winrt.windows.storage import FileAccessMode, StorageFile  # type: ignore[import-not-found]

    engine = _get_winrt_ocr_engine()
    if engine is None:
        return []

    sf = await StorageFile.get_file_from_path_async(os.path.abspath(image_path))
    stream = await sf.open_async(FileAccessMode.READ)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)

    items: list[dict[str, Any]] = []
    for line in result.lines:
        words = list(line.words)
        if not words:
            continue
        x1 = min(w.bounding_rect.x for w in words)
        y1 = min(w.bounding_rect.y for w in words)
        x2 = max(w.bounding_rect.x + w.bounding_rect.width for w in words)
        y2 = max(w.bounding_rect.y + w.bounding_rect.height for w in words)
        txt = str(line.text or "").strip()[:70]
        if txt:
            items.append({
                "role": "text",
                "name": txt,
                "value": "",
                "rect": [int(x1), int(y1), int(x2), int(y2)],
                "cx": int((x1 + x2) // 2),
                "cy": int((y1 + y2) // 2),
                "is_password": False,
                "source": "ocr",
            })
    return items


def _ps_ocr_fallback(image_path: str) -> list[dict[str, Any]]:
    ps = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
        "[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] | Out-Null; "
        "[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null; "
        "[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null; "
        "$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
        "function Await($op, $t) { $m = $asTask.MakeGenericMethod($t); $task = $m.Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }; "
        f"$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{image_path.replace(chr(39), chr(39)*2)}')) ([Windows.Storage.StorageFile]); "
        "$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]); "
        "$dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder]); "
        "$bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]); "
        "$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
        "$res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult]); "
        "$out = @(); foreach ($ln in $res.Lines) { $ws = $ln.Words; if ($ws.Count -gt 0) { "
        "$x1 = ($ws | ForEach-Object { $_.BoundingRect.X } | Measure-Object -Minimum).Minimum; "
        "$y1 = ($ws | ForEach-Object { $_.BoundingRect.Y } | Measure-Object -Minimum).Minimum; "
        "$x2 = ($ws | ForEach-Object { $_.BoundingRect.X + $_.BoundingRect.Width } | Measure-Object -Maximum).Maximum; "
        "$y2 = ($ws | ForEach-Object { $_.BoundingRect.Y + $_.BoundingRect.Height } | Measure-Object -Maximum).Maximum; "
        "$out += @{ text = [string]$ln.Text; x1 = [int]$x1; y1 = [int]$y1; x2 = [int]$x2; y2 = [int]$y2 } } }; "
        "$out | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            stderr=subprocess.DEVNULL,
            timeout=6.0,
            creationflags=core_paths.NO_WINDOW_FLAG,
        ).decode("utf-8", errors="ignore").strip()
        if not out:
            return []
        rows = json.loads(out)
        if isinstance(rows, dict):
            rows = [rows]
        items: list[dict[str, Any]] = []
        for r in rows:
            txt = str(r.get("text") or "").strip()[:70]
            if not txt:
                continue
            x1, y1, x2, y2 = int(r["x1"]), int(r["y1"]), int(r["x2"]), int(r["y2"])
            items.append({
                "role": "text",
                "name": txt,
                "value": "",
                "rect": [x1, y1, x2, y2],
                "cx": (x1 + x2) // 2,
                "cy": (y1 + y2) // 2,
                "is_password": False,
                "source": "ocr",
            })
        return items
    except Exception:
        return []


def ocr_image_bytes(
    image_bytes: bytes,
    *,
    orig_left: int = 0,
    orig_top: int = 0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    max_items: int = 45,
) -> list[dict[str, Any]]:
    """Extract screen text with physical screen coordinates from PNG/JPEG bytes (0 VRAM)."""
    if sys.platform != "win32" or not image_bytes:
        return []
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
            tf.write(image_bytes)
            tmp_path = tf.name
        items: list[dict[str, Any]] = []
        try:
            in_running_loop = False
            try:
                asyncio.get_running_loop()
                in_running_loop = True
            except RuntimeError:
                in_running_loop = False
            if in_running_loop:
                box: list[Any] = []
                err_box: list[BaseException] = []

                def _runner() -> None:
                    try:
                        box.append(asyncio.run(_winrt_ocr_file(tmp_path)))
                    except BaseException as exc:
                        err_box.append(exc)

                t = threading.Thread(target=_runner, daemon=True, name="skydive-ocr")
                t.start()
                t.join(timeout=6.0)
                if err_box:
                    raise err_box[0]
                items = box[0] if box else []
            else:
                items = asyncio.run(_winrt_ocr_file(tmp_path))
        except Exception:
            items = _ps_ocr_fallback(tmp_path)
        for it in items:
            x1, y1, x2, y2 = it["rect"]
            px1 = int(round(orig_left + x1 * scale_x))
            py1 = int(round(orig_top + y1 * scale_y))
            px2 = int(round(orig_left + x2 * scale_x))
            py2 = int(round(orig_top + y2 * scale_y))
            it["rect"] = [px1, py1, px2, py2]
            it["cx"] = (px1 + px2) // 2
            it["cy"] = (py1 + py2) // 2
        return items[:max_items]
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
