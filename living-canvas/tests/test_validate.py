"""Bad paths and bad file types stop the run before any video is made."""

from pathlib import Path

import pytest
from PIL import Image

from living_canvas.errors import ValidationError
from living_canvas.validate import (
    clean_title,
    load_painting,
    resolve_audio,
    resolve_captions,
    resolve_image,
)


def test_missing_image():
    with pytest.raises(ValidationError, match="does not exist"):
        resolve_image("/tmp/living-canvas-no-such-painting.jpg")


def test_directory_is_not_an_image(tmp_path):
    with pytest.raises(ValidationError, match="not a file"):
        resolve_image(str(tmp_path))


def test_text_file_with_an_image_suffix_is_rejected(tmp_path):
    path = tmp_path / "notes.jpg"
    path.write_text("this is not a painting", encoding="utf-8")
    with pytest.raises(ValidationError, match="Could not read"):
        load_painting(resolve_image(str(path)))


def test_real_image_loads_as_rgb(tmp_path):
    path = tmp_path / "swatch.png"
    Image.new("RGB", (96, 80), (10, 20, 30)).save(path)
    rgb = load_painting(resolve_image(str(path)))
    assert rgb.shape == (80, 96, 3)
    assert tuple(int(v) for v in rgb[0, 0]) == (10, 20, 30)


def test_caption_suffix_and_title_rules(tmp_path):
    bad = tmp_path / "caps.pdf"
    bad.write_text("nope", encoding="utf-8")
    with pytest.raises(ValidationError, match="caption"):
        resolve_captions(str(bad))
    with pytest.raises(ValidationError, match="line breaks"):
        clean_title("First\nLight")
    with pytest.raises(ValidationError, match="empty"):
        clean_title("   ")
    assert clean_title("  Demo  ") == "Demo"


def test_music_suffix(tmp_path):
    path = tmp_path / "track.txt"
    path.write_text("not audio", encoding="utf-8")
    with pytest.raises(ValidationError, match="music"):
        resolve_audio(str(path))


def test_cli_rejects_a_missing_painting():
    from living_canvas.cli import main

    code = main(
        [
            "render",
            "--image",
            "/tmp/living-canvas-no-such-painting.jpg",
            "--title",
            "Demo",
            "--line",
            "The sky illuminates.",
            "--out",
            "/tmp/living-canvas-should-not-matter",
        ]
    )
    assert code == 2
    assert not Path("/tmp/living-canvas-should-not-matter").exists()
