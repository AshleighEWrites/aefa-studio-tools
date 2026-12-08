"""Read caption sets from a markdown file.

Caption files are data. Nothing in them is executed, imported, or passed to a shell.
A line is either one screen, or several screens when it contains " / ".
"""

from __future__ import annotations

import re
from pathlib import Path

from living_canvas.errors import ValidationError

_SET_RE = re.compile(r"^##\s+Set\s+(\d+)\s*[,.]\s*(.*?)\s*$", re.IGNORECASE)
_NUM_RE = re.compile(r"^\s*\d+\.\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*[-*]\s+(.+?)\s*$")
_SPLIT_RE = re.compile(r"\s+/\s+")

MAX_LINE_CHARS = 240
MAX_FILE_BYTES = 1_000_000


def read_caption_text(path: Path) -> str:
    """Read a caption file as UTF-8 text. Reject anything that is not plain text."""
    raw = path.read_bytes()
    if len(raw) > MAX_FILE_BYTES:
        raise ValidationError("Caption file is larger than 1 MB. It was not read.")
    if b"\x00" in raw:
        raise ValidationError(
            "Caption file contains a null byte. It was not treated as a program."
        )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("Caption file must be UTF-8 text.") from exc


def captions_from_file(path: Path, set_number: int | None) -> list[str]:
    """Read the screens of one numbered set from a caption file."""
    return select_captions(read_caption_text(path), set_number)


def captions_from_lines(lines: list[str]) -> list[str]:
    """Captions passed on the command line, one --line per screen (or " / " splits)."""
    if not lines:
        raise ValidationError("Pass at least one --line, or a --captions file.")
    out: list[str] = []
    for line in lines:
        out.extend(_screens(line))
    if not out:
        raise ValidationError("No caption text was given.")
    return out


def select_captions(text: str, set_number: int | None) -> list[str]:
    """Pick the screens to show from caption text and an optional set number."""
    sets = _parse_sets(text)
    if not sets:
        loose = _parse_loose(text)
        if set_number is not None:
            raise ValidationError(
                "This caption file has no numbered sets. "
                "Drop --set, or add a heading like '## Set 3. Name'."
            )
        if not loose:
            raise ValidationError("No caption lines found in that file.")
        return loose

    available = ", ".join(str(n) for n in sorted(sets))
    if set_number is None:
        raise ValidationError(
            f"This caption file has sets {available}. Pass --set with one of those numbers."
        )
    if set_number not in sets:
        raise ValidationError(
            f"Set {set_number} is not in this caption file. Sets in the file: {available}."
        )
    lines = sets[set_number]
    if not lines:
        raise ValidationError(f"Set {set_number} has no caption lines.")
    return lines


def _parse_sets(text: str) -> dict[int, list[str]]:
    """Split caption text into numbered sets."""
    sets: dict[int, list[str]] = {}
    current: int | None = None
    found = False
    for raw in text.splitlines():
        if raw.startswith("## "):
            match = _SET_RE.match(raw)
            if match:
                found = True
                current = int(match.group(1))
                sets.setdefault(current, [])
            else:
                current = None
            continue
        if not found or current is None:
            continue
        match = _NUM_RE.match(raw) or _BULLET_RE.match(raw)
        if not match:
            continue
        sets[current].extend(_screens(match.group(1)))
    return sets if found else {}


def _parse_loose(text: str) -> list[str]:
    """Read caption lines from text that has no set headings."""
    numbered: list[str] = []
    plain: list[str] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _NUM_RE.match(raw) or _BULLET_RE.match(raw)
        if match:
            numbered.extend(_screens(match.group(1)))
        else:
            plain.extend(_screens(stripped))
    return numbered or plain


def _screens(piece: str) -> list[str]:
    """Split one line into screens on ' / '."""
    parts = _SPLIT_RE.split(piece)
    return [_clean_line(part) for part in parts if part.strip()]


def _clean_line(piece: str) -> str:
    """Trim one caption line and reject control characters."""
    if any(ord(ch) < 32 and ch != "\t" for ch in piece):
        raise ValidationError(
            "A caption contains hidden control characters. It was not used."
        )
    text = re.sub(r"[ \t]+", " ", piece).strip()
    if not text:
        raise ValidationError("A caption line is empty.")
    if len(text) > MAX_LINE_CHARS:
        raise ValidationError(
            "A caption line is longer than 240 characters. "
            "Split it in the caption file with ' / '."
        )
    return text
