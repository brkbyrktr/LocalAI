"""Fast DPI-aware screen capture (mss), frame-diff detection, and Set-of-Mark (SoM) annotator for Skydive."""

from __future__ import annotations

import base64
import io
import threading
import time
from dataclasses import dataclass
from typing import Any

import mss
import numpy as np
from PIL import Image, ImageDraw, ImageFont


@dataclass
class CaptureFrame:
    image_bytes: bytes
    b64: str
    mime: str
    orig_left: int
    orig_top: int
    orig_width: int
    orig_height: int
    scaled_width: int
    scaled_height: int
    monitor_index: int
    capture_ms: float
    frame_hash: bytes
    changed: bool
    raw_image_bytes: bytes = b""
    raw_width: int = 0
    raw_height: int = 0

    def to_physical(self, sx: float, sy: float) -> tuple[int, int]:
        """Map scaled VLM coordinates back to exact physical Win32 screen coordinates."""
        rx = max(0.0, min(float(self.scaled_width), float(sx)))
        ry = max(0.0, min(float(self.scaled_height), float(sy)))
        px = int(round(self.orig_left + rx * (self.orig_width / max(1, self.scaled_width))))
        py = int(round(self.orig_top + ry * (self.orig_height / max(1, self.scaled_height))))
        return px, py

    def to_scaled(self, px: float, py: float) -> tuple[int, int]:
        """Map physical screen coordinates to scaled VLM image coordinates."""
        sx = int(round((px - self.orig_left) * (self.scaled_width / max(1, self.orig_width))))
        sy = int(round((py - self.orig_top) * (self.scaled_height / max(1, self.orig_height))))
        return sx, sy


def _compute_thumb_hash(img: Image.Image) -> bytes:
    """Fast 64x36 grayscale thumbnail used for accurate frame change ratio calculation."""
    thumb = img.convert("L").resize((64, 36), Image.Resampling.BILINEAR)
    return thumb.tobytes()


def frame_diff_ratio(h1: bytes | None, h2: bytes | None) -> float:
    if not h1 or not h2 or len(h1) != len(h2):
        return 1.0
    a = np.frombuffer(h1, dtype=np.uint8).astype(np.int16)
    b = np.frombuffer(h2, dtype=np.uint8).astype(np.int16)
    diff = np.abs(a - b)
    return float(np.mean(diff > 10))


def _load_som_font(size: int = 13) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def draw_set_of_mark(
    img: Image.Image,
    elements: list[dict[str, Any]],
    *,
    orig_left: int,
    orig_top: int,
    orig_width: int,
    orig_height: int,
) -> Image.Image:
    """Overlay crisp [1]..[N] tags on an off-screen copy for the VLM without altering the user's display."""
    out = img.copy().convert("RGBA")
    overlay = Image.new("RGBA", out.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _load_som_font(12)
    sx_ratio = out.width / max(1, orig_width)
    sy_ratio = out.height / max(1, orig_height)

    palette = (
        (59, 130, 246),
        (16, 185, 129),
        (245, 158, 11),
        (236, 72, 153),
        (139, 92, 246),
    )

    for el in elements[:65]:
        eid = el.get("id")
        rect = el.get("rect")
        if not eid or not rect or len(rect) != 4:
            continue
        x1 = int((rect[0] - orig_left) * sx_ratio)
        y1 = int((rect[1] - orig_top) * sy_ratio)
        x2 = int((rect[2] - orig_left) * sx_ratio)
        y2 = int((rect[3] - orig_top) * sy_ratio)
        if x2 <= 0 or y2 <= 0 or x1 >= out.width or y1 >= out.height:
            continue
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(out.width - 1, x2), min(out.height - 1, y2)
        if (x2 - x1) < 6 or (y2 - y1) < 6:
            continue
        col = palette[int(eid) % len(palette)]
        draw.rectangle((x1, y1, x2, y2), outline=col + (210,), width=2)
        label = str(eid)
        tw = max(12, len(label) * 8 + 6)
        th = 16
        ly1 = max(0, y1 - th if y1 >= th else y1)
        lx1 = max(0, min(out.width - tw - 1, x1))
        draw.rounded_rectangle((lx1, ly1, lx1 + tw, ly1 + th), radius=4, fill=col + (235,))
        draw.text((lx1 + 4, ly1 + 1), label, font=font, fill=(255, 255, 255, 255))

    return Image.alpha_composite(out, overlay).convert("RGB")


class DesktopVision:
    """Thread-safe MSS desktop frame grabber with monitor selection, scaling, and diff tracking."""

    def __init__(self, *, max_dim: int = 1120, jpeg_quality: int = 74) -> None:
        self.max_dim = max_dim
        self.jpeg_quality = jpeg_quality
        self._last_hash: bytes | None = None
        self.last_frame: CaptureFrame | None = None
        self._tls = threading.local()

    def _get_sct(self) -> Any:
        sct = getattr(self._tls, "sct", None)
        if sct is None:
            sct = mss.MSS()
            self._tls.sct = sct
        return sct

    def list_monitors(self) -> list[dict[str, Any]]:
        sct = self._get_sct()
        return [
            {
                "index": idx,
                "left": int(m["left"]),
                "top": int(m["top"]),
                "width": int(m["width"]),
                "height": int(m["height"]),
                "is_primary": idx == 1,
            }
            for idx, m in enumerate(sct.monitors)
            if idx >= 1
        ]

    def capture(
        self,
        *,
        monitor_index: int = 1,
        som_elements: list[dict[str, Any]] | None = None,
        jpeg_quality: int | None = None,
        return_raw_bytes: bool = False,
    ) -> CaptureFrame:
        t0 = time.perf_counter()
        sct = self._get_sct()
        mon_idx = monitor_index if 1 <= monitor_index < len(sct.monitors) else 1
        mon = sct.monitors[mon_idx]
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

        orig_l, orig_t = int(mon["left"]), int(mon["top"])
        orig_w, orig_h = int(mon["width"]), int(mon["height"])

        h_bytes = _compute_thumb_hash(img)
        changed = frame_diff_ratio(self._last_hash, h_bytes) > 0.008
        self._last_hash = h_bytes

        if max(img.width, img.height) > self.max_dim:
            scale = self.max_dim / float(max(img.width, img.height))
            img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.Resampling.BILINEAR)

        q = int(jpeg_quality or self.jpeg_quality)
        raw_bytes = b""
        raw_w, raw_h = img.width, img.height
        if som_elements:
            if return_raw_bytes:
                rbuf = io.BytesIO()
                img.save(rbuf, format="JPEG", quality=max(82, q), optimize=False)
                raw_bytes = rbuf.getvalue()
            img = draw_set_of_mark(
                img,
                som_elements,
                orig_left=orig_l,
                orig_top=orig_t,
                orig_width=orig_w,
                orig_height=orig_h,
            )

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=q, optimize=False)
        jpeg_bytes = buf.getvalue()
        if return_raw_bytes and not raw_bytes:
            raw_bytes = jpeg_bytes
        dt_ms = (time.perf_counter() - t0) * 1000.0
        frame = CaptureFrame(
            image_bytes=jpeg_bytes,
            b64=base64.b64encode(jpeg_bytes).decode("ascii"),
            mime="image/jpeg",
            orig_left=orig_l,
            orig_top=orig_t,
            orig_width=orig_w,
            orig_height=orig_h,
            scaled_width=img.width,
            scaled_height=img.height,
            monitor_index=mon_idx,
            capture_ms=round(dt_ms, 2),
            frame_hash=h_bytes,
            changed=changed,
            raw_image_bytes=raw_bytes,
            raw_width=raw_w,
            raw_height=raw_h,
        )
        self.last_frame = frame
        return frame

    def wait_for_change(
        self,
        *,
        baseline_hash: bytes | None = None,
        timeout_sec: float = 1.6,
        poll_sec: float = 0.12,
        min_diff_ratio: float = 0.01,
        monitor_index: int = 1,
    ) -> bool:
        ref = baseline_hash if baseline_hash is not None else self._last_hash
        deadline = time.monotonic() + timeout_sec
        sct = self._get_sct()
        mon_idx = monitor_index if 1 <= monitor_index < len(sct.monitors) else 1
        mon = sct.monitors[mon_idx]
        while time.monotonic() < deadline:
            raw = sct.grab(mon)
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
            cur_h = _compute_thumb_hash(img)
            if frame_diff_ratio(ref, cur_h) >= min_diff_ratio:
                self._last_hash = cur_h
                return True
            time.sleep(poll_sec)
        return False
