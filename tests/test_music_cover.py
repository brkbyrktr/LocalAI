from __future__ import annotations

from pathlib import Path

from PIL import Image

from core import music_cover as mc


def test_generate_cover_art_and_prompt(tmp_path: Path):
    for genre, title in (("edm", "Gece Yarısı"), ("jazz", "Loş Kulüp"), ("anatolian_rock", "Kızıl Güneş")):
        out = tmp_path / f"{genre}.jpg"
        mc.generate_cover_art(out, title=title, genre=genre, genre_label=genre.upper(), prompt="moody atmosphere", bpm=110)
        assert out.is_file() and out.stat().st_size > 4000
        with Image.open(out) as im:
            assert im.size == (512, 512)

    p = mc.build_ai_cover_prompt("Gece", "EDM", "deep synth pads")
    assert "album cover art" in p and "no text" in p
