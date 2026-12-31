"""Crisp icon generator for LocalAI Studio desktop shell and system tray."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw

PROD_ROOT = Path(__file__).resolve().parent
ASSETS_DIR = PROD_ROOT / "assets"
ICON_PATH = ASSETS_DIR / "localai_studio.ico"
ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

TrayState = Literal["active", "running", "passive", "offline"]


def _hex_points(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(6):
        angle = math.radians(-90 + i * 60)
        pts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return pts


def render_app_image(size: int = 256, *, dimmed: bool = False) -> Image.Image:
    """Render the LocalAI Studio hexagon logo with 4x supersampling."""
    scale = 4
    hi = size * scale
    img = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(hi * 0.06)
    corner = int(hi * 0.23)
    bg_color = (16, 20, 30, 255) if not dimmed else (24, 27, 36, 255)
    border_color = (56, 74, 122, 230) if not dimmed else (68, 74, 92, 180)
    border_w = max(2, int(hi * 0.024))

    # Rounded dark glass card background
    draw.rounded_rectangle(
        [pad, pad, hi - pad, hi - pad],
        radius=corner,
        fill=bg_color,
        outline=border_color,
        width=border_w,
    )

    # Subtle inner radial glow (properly alpha-composited onto the dark glass card)
    cx = hi / 2.0
    cy = hi / 2.0
    if not dimmed:
        glow_layer = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
        glow_draw = ImageDraw.Draw(glow_layer)
        glow_r = hi * 0.31
        glow_draw.ellipse(
            [cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r],
            fill=(123, 150, 255, 34),
        )
        img = Image.alpha_composite(img, glow_layer)
        draw = ImageDraw.Draw(img)

    # Hexagon outline matching web_ui/index.html brand mark
    hex_r = hi * 0.285
    pts = _hex_points(cx, cy, hex_r)
    stroke_color = (123, 150, 255, 255) if not dimmed else (126, 136, 160, 210)
    stroke_w = max(3, int(hi * 0.068))
    draw.polygon(pts, outline=None, fill=None)
    # Draw crisp joined segments + rounded caps at vertices
    closed = pts + [pts[0]]
    draw.line(closed, fill=stroke_color, width=stroke_w, joint="curve")
    cap_r = stroke_w * 0.46
    for px, py in pts:
        draw.ellipse([px - cap_r, py - cap_r, px + cap_r, py + cap_r], fill=stroke_color)

    # Center dot
    dot_r = hi * 0.095
    dot_color = (158, 182, 255, 255) if not dimmed else (130, 140, 162, 190)
    draw.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=dot_color)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def render_tray_icon(state: TrayState = "active", size: int = 64) -> Image.Image:
    """Render a crisp system tray icon with optional corner status badge."""
    base = render_app_image(size * 2, dimmed=(state == "passive"))
    draw = ImageDraw.Draw(base)

    badge_colors: dict[str, tuple[int, int, int, int]] = {
        "active": (74, 222, 128, 255),    # green
        "running": (251, 191, 36, 255),   # amber
        "offline": (251, 113, 133, 255),  # rose
    }
    color = badge_colors.get(state)
    if color is not None:
        w, h = base.size
        r = w * 0.165
        bx = w - r - w * 0.04
        by = h - r - h * 0.04
        ring = w * 0.045
        draw.ellipse([bx - r - ring, by - r - ring, bx + r + ring, by + r + ring], fill=(12, 15, 22, 255))
        draw.ellipse([bx - r, by - r, bx + r, by + r], fill=color)

    return base.resize((size, size), Image.Resampling.LANCZOS)


def ensure_app_icon(path: Path = ICON_PATH, *, force: bool = False) -> Path:
    """Generate multi-size Windows .ico if missing or force=True."""
    if path.is_file() and not force:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    master = render_app_image(256, dimmed=False)
    master.save(str(path), format="ICO", sizes=ICON_SIZES)
    return path


if __name__ == "__main__":
    out = ensure_app_icon(force=True)
    print(f"Generated icon: {out}")
