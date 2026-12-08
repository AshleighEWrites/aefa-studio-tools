"""Check paths and file types before any rendering starts.

Paths are opened as data. They are never passed to a shell.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from living_canvas.errors import RenderError, ValidationError

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
AUDIO_SUFFIXES = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".aif", ".aiff"}
CAPTION_SUFFIXES = {".md", ".markdown", ".txt"}

_MAX_IMAGE_BYTES = 40_000_000
_MAX_AUDIO_BYTES = 80_000_000
_MAX_EDGE = 8000
_MAX_PIXELS = 40_000_000


def require_tool(name: str) -> str:
    """Find a command line tool or raise a clear error."""
    from shutil import which

    found = which(name)
    if not found:
        raise RenderError(
            f"{name} is not installed. On Linux, install it with: sudo apt-get install ffmpeg"
        )
    return found


def resolve_file(path: str, suffixes: set[str], kind: str, max_bytes: int) -> Path:
    """Check that a path is a file of an allowed type and size."""
    if not path or not str(path).strip():
        raise ValidationError(f"Missing {kind} path.")
    raw = str(path)
    if "\x00" in raw:
        raise ValidationError(f"The {kind} path is not valid.")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    try:
        resolved = candidate.resolve(strict=False)
    except OSError as exc:
        raise ValidationError(f"The {kind} path is not valid: {path}") from exc
    if resolved.name.startswith("-"):
        raise ValidationError(f"The {kind} file name cannot start with '-'.")
    if not resolved.exists():
        raise ValidationError(f"The {kind} file does not exist: {resolved}")
    if not resolved.is_file():
        raise ValidationError(f"The {kind} path is not a file: {resolved}")
    suffix = resolved.suffix.lower()
    if suffix not in suffixes:
        allowed = ", ".join(sorted(suffixes))
        raise ValidationError(
            f"The {kind} file must be one of: {allowed}. Got '{suffix or 'no extension'}'."
        )
    size = resolved.stat().st_size
    if size <= 0:
        raise ValidationError(f"The {kind} file is empty: {resolved}")
    if size > max_bytes:
        raise ValidationError(f"The {kind} file is too large: {resolved}")
    return resolved


def resolve_image(path: str) -> Path:
    """Check the painting image path."""
    return resolve_file(path, IMAGE_SUFFIXES, "painting image", _MAX_IMAGE_BYTES)


def resolve_audio(path: str) -> Path:
    """Check the music file path."""
    return resolve_file(path, AUDIO_SUFFIXES, "music", _MAX_AUDIO_BYTES)


def resolve_captions(path: str) -> Path:
    """Check the caption file path."""
    return resolve_file(path, CAPTION_SUFFIXES, "caption", 1_000_000)


def resolve_output_dir(path: str) -> Path:
    """Check the output folder, creating it if needed."""
    if not path or not str(path).strip():
        raise ValidationError("Pass --out with a folder for the videos.")
    if "\x00" in str(path):
        raise ValidationError("The output path is not valid.")
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    resolved = candidate.resolve(strict=False)
    if resolved.exists() and not resolved.is_dir():
        raise ValidationError(f"--out must be a folder, not a file: {resolved}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def clean_title(title: str) -> str:
    """Validate and trim the painting title."""
    if not isinstance(title, str):
        raise ValidationError("The title must be text.")
    text = title.strip()
    if not text:
        raise ValidationError("The title is empty.")
    if len(text) > 120:
        raise ValidationError("The title is longer than 120 characters.")
    if any(ord(ch) < 32 for ch in text):
        raise ValidationError("The title cannot contain line breaks or control characters.")
    return text


def parse_formats(value: str) -> list[str]:
    """Parse the formats option into a list."""
    key = value.strip().lower().replace(" ", "")
    table = {
        "both": ["landscape", "portrait"],
        "all": ["landscape", "portrait"],
        "landscape": ["landscape"],
        "16:9": ["landscape"],
        "16x9": ["landscape"],
        "portrait": ["portrait"],
        "vertical": ["portrait"],
        "9:16": ["portrait"],
        "9x16": ["portrait"],
    }
    if key not in table:
        raise ValidationError("--formats must be both, landscape, or portrait.")
    return table[key]


def load_painting(path: Path) -> np.ndarray:
    """Open the painting as RGB. Honor the camera orientation flag. Do not recolour it."""
    try:
        with Image.open(path) as probe:
            probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValidationError(f"Could not read this as an image: {path}") from exc
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGB")
            width, height = im.size
            if width < 64 or height < 64:
                raise ValidationError("Painting image is too small. It needs to be at least 64 by 64.")
            if width > _MAX_EDGE or height > _MAX_EDGE or width * height > _MAX_PIXELS:
                raise ValidationError("Painting image is too large to render safely.")
            array = np.asarray(im, dtype=np.uint8)
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValidationError(f"Could not read this as an image: {path}") from exc
    if array.ndim != 3 or array.shape[2] != 3:
        raise ValidationError("Painting image must be a colour image.")
    return np.ascontiguousarray(array)


def probe_json(path: Path) -> dict:
    """Run ffprobe and return its JSON."""
    ffprobe = require_tool("ffprobe")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_streams",
        "-show_format",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise ValidationError(f"Could not read {path.name}. {detail}".strip())
    try:
        return json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Could not read {path.name}.") from exc


def require_audio(path: Path) -> None:
    """Raise if a music file has no audio stream."""
    info = probe_json(path)
    streams = info.get("streams") or []
    if not any(stream.get("codec_type") == "audio" for stream in streams):
        raise ValidationError(
            f"{path.name} has no audio. Pass a music file, or leave --music off to render silent."
        )
