"""Fast zero-VRAM procedural album cover generator for generated music tracks."""

from __future__ import annotations

import hashlib
import math
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

GENRE_PALETTES: dict[str, tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = {
    "pop": ((236, 72, 153), (99, 102, 241), (18, 12, 34)),
    "rock": ((220, 38, 38), (245, 158, 11), (16, 11, 14)),
    "anatolian_rock": ((217, 119, 6), (190, 24, 93), (20, 12, 16)),
    "arabesque": ((147, 51, 234), (217, 119, 6), (15, 10, 26)),
    "edm": ((6, 182, 212), (139, 92, 246), (10, 12, 28)),
    "lofi": ((244, 114, 182), (96, 165, 250), (19, 18, 36)),
    "jazz": ((217, 119, 6), (120, 53, 15), (14, 12, 18)),
    "ballad": ((56, 189, 248), (129, 140, 248), (11, 16, 30)),
    "cinematic": ((239, 68, 68), (59, 130, 246), (9, 10, 18)),
    "custom": ((123, 150, 255), (244, 114, 182), (12, 14, 26)),
}


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "DejaVuSans-Bold.ttf"]
        if bold
        else ["segoeui.ttf", "arial.ttf", "calibri.ttf", "DejaVuSans.ttf"]
    )
    for name in candidates:
        for base in (
            Path("C:/Windows/Fonts"),
            Path("/System/Library/Fonts/Supplemental"),
            Path("/Library/Fonts"),
            Path("/usr/share/fonts/truetype/dejavu"),
            Path("/usr/share/fonts/truetype/liberation"),
            Path("/usr/share/fonts/TTF"),
        ):
            fp = base / name
            if fp.is_file():
                try:
                    return ImageFont.truetype(str(fp), size=size)
                except Exception:
                    continue
    return ImageFont.load_default()


def generate_cover_art(
    dest_path: Path,
    *,
    title: str = "LocalAI Track",
    genre: str = "custom",
    genre_label: str = "",
    prompt: str = "",
    bpm: int = 0,
    size: int = 512,
) -> Path:
    """Create a rich square album cover image instantly (~25ms, CPU only) tailored to genre and prompt."""
    seed_int = int(hashlib.sha256(f"{title}|{genre}|{prompt}|{bpm}".encode("utf-8")).hexdigest()[:12], 16)
    rng = random.Random(seed_int)
    c1, c2, bg = GENRE_PALETTES.get(genre.lower(), GENRE_PALETTES["custom"])

    img = Image.new("RGBA", (size, size), bg + (255,))
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)

    # Three organic atmospheric orbs
    for col, alpha, rad_range in ((c1, 185, (0.38, 0.56)), (c2, 170, (0.34, 0.50)), (c1, 95, (0.24, 0.38))):
        cx = int(size * rng.uniform(0.18, 0.82))
        cy = int(size * rng.uniform(0.16, 0.72))
        rad = int(size * rng.uniform(*rad_range))
        gd.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=col + (alpha,))

    glow = glow.filter(ImageFilter.GaussianBlur(radius=size * 0.14))
    img = Image.alpha_composite(img, glow)

    # Subtle vinyl / halo rings + equalizer bars
    ov = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    cx, cy = size // 2, int(size * 0.42)
    for mult, alpha in ((0.30, 52), (0.24, 38), (0.17, 68)):
        r = int(size * mult)
        od.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, alpha), width=2)
    od.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), fill=c2 + (190,))

    bar_count = 26
    total_w = int(size * 0.58)
    step = total_w / bar_count
    bx0 = (size - total_w) / 2
    by_mid = int(size * 0.42)
    for i in range(bar_count):
        env = math.sin((i / (bar_count - 1)) * math.pi)
        bh = max(6, int(size * 0.16 * env * rng.uniform(0.35, 1.0)))
        x = int(bx0 + i * step)
        w = max(3, int(step * 0.56))
        od.rounded_rectangle((x, by_mid - bh // 2, x + w, by_mid + bh // 2), radius=w // 2, fill=(255, 255, 255, 165))

    # Dark bottom vignette for crisp title contrast
    for y in range(int(size * 0.56), size):
        t = max(0.0, (y - size * 0.56) / (size * 0.44))
        a = int(205 * (t ** 1.4))
        od.line([(0, y), (size, y)], fill=(8, 10, 18, a))

    img = Image.alpha_composite(img, ov)

    draw = ImageDraw.Draw(img)
    pad = int(size * 0.075)
    f_tag = _load_font(max(13, int(size * 0.033)), bold=True)
    f_title = _load_font(max(20, int(size * 0.068)), bold=True)
    f_sub = _load_font(max(13, int(size * 0.032)), bold=False)

    tag_text = (genre_label or genre or "MUSIC").upper()
    draw.text((pad, int(size * 0.72)), tag_text, font=f_tag, fill=(215, 224, 255, 225))

    clean_title = (title or "LocalAI Track").strip()
    if len(clean_title) > 22:
        clean_title = clean_title[:20].rstrip() + "…"
    draw.text((pad, int(size * 0.77)), clean_title, font=f_title, fill=(255, 255, 255, 248))

    meta_parts = ["LocalAI Studio"]
    if bpm:
        meta_parts.append(f"{bpm} BPM")
    draw.text((pad, int(size * 0.875)), "  ·  ".join(meta_parts), font=f_sub, fill=(190, 200, 224, 200))

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(str(dest_path), format="JPEG", quality=90)
    return dest_path


def build_ai_cover_prompt(title: str, genre_label: str, music_prompt: str) -> str:
    """Turn track metadata into a crisp square album-cover art prompt for ComfyUI."""
    style = (music_prompt or genre_label or "electronic music").strip()[:280]
    return (
        f"iconic square music album cover art inspired by {genre_label or 'modern music'}, {style}, "
        "moody cinematic lighting, deep rich shadows, editorial photography aesthetic, atmospheric depth, "
        "clean minimalist composition, no text, no letters, no words, no logo, no watermark, ultra detailed"
    )
