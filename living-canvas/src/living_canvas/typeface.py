"""Draw text with the bundled EB Garamond. Words are wrapped, never trimmed."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from living_canvas.constants import END_BG, INK, SIGNATURE
from living_canvas.errors import ValidationError

_FONT_PATH = Path(__file__).resolve().parent / "fonts" / "EBGaramond-Variable.ttf"


def font(size: int, weight: str = "Medium") -> ImageFont.FreeTypeFont:
    """Load the bundled typeface at a size and weight."""
    if not _FONT_PATH.is_file():
        raise ValidationError(f"The bundled font is missing: {_FONT_PATH}")
    face = ImageFont.truetype(str(_FONT_PATH), size=size)
    face.set_variation_by_name(weight)
    return face


def wrap_text(text: str, face: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Wrap text to a maximum pixel width."""
    words = text.split()
    if not words:
        return [""]
    measure = _measurer()
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if measure.textlength(trial, font=face) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


@lru_cache(maxsize=1)
def _measurer() -> ImageDraw.ImageDraw:
    """A small drawing surface used only to measure text."""
    return ImageDraw.Draw(Image.new("RGB", (8, 8)))


def text_sprite(lines: list[str], face: ImageFont.FreeTypeFont, max_width: int) -> np.ndarray:
    """RGBA sprite, cropped to the ink, with the words centred as a block."""
    wrapped: list[str] = []
    for line in lines:
        wrapped.extend(wrap_text(line, face, max_width))
    if not wrapped:
        raise ValidationError("There is no text to draw.")
    measure = _measurer()
    widths = [measure.textlength(line, font=face) for line in wrapped]
    text_w = max(1, int(math.ceil(max(widths))))
    # Draw large, then crop to the real ink so accents are not clipped.
    pad = face.size * 2
    canvas_w = text_w + pad * 2
    canvas_h = face.size * (len(wrapped) + 2) * 2 + pad
    image = Image.new("RGBA", (max(canvas_w, 8), max(canvas_h, 8)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    y = pad
    gap = max(4, int(face.size * 0.28))
    for line in wrapped:
        draw.text((image.size[0] / 2, y), line, font=face, fill=INK + (255,), anchor="ma")
        y += face.size + gap
    sprite = _crop_alpha(np.asarray(image))
    if sprite.shape[1] > max_width + face.size:
        # A single word wider than the frame. We still do not trim it; the caller checks.
        pass
    return sprite


def _crop_alpha(image: np.ndarray, pad: int = 2) -> np.ndarray:
    """Crop a text sprite to its visible pixels."""
    alpha = image[..., 3]
    ys, xs = np.where(alpha > 0)
    if len(xs) == 0:
        raise ValidationError("Text did not draw. Check that the caption is plain text.")
    y0 = max(0, int(ys.min()) - pad)
    y1 = min(image.shape[0], int(ys.max()) + pad + 1)
    x0 = max(0, int(xs.min()) - pad)
    x1 = min(image.shape[1], int(xs.max()) + pad + 1)
    return np.ascontiguousarray(image[y0:y1, x0:x1])


def blit(dst: np.ndarray, sprite: np.ndarray, left: int, top: int, opacity: float) -> None:
    """Composite an RGBA sprite onto an RGB frame. opacity is 0..1."""
    if opacity <= 0.0 or sprite.size == 0:
        return
    sh, sw = sprite.shape[:2]
    frame_h, frame_w = dst.shape[:2]
    x0, y0 = int(left), int(top)
    x1, y1 = x0 + sw, y0 + sh
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(frame_w, x1), min(frame_h, y1)
    if cx0 >= cx1 or cy0 >= cy1:
        return
    src = sprite[cy0 - y0 : cy1 - y0, cx0 - x0 : cx1 - x0]
    alpha = src[..., 3:4].astype(np.float32) * (opacity / 255.0)
    if float(alpha.max()) <= 0.0:
        return
    rgb = src[..., :3].astype(np.float32)
    region = dst[cy0:cy1, cx0:cx1]
    mixed = region.astype(np.float32) * (1.0 - alpha) + rgb * alpha
    region[:] = np.clip(np.rint(mixed), 0, 255).astype(np.uint8)


def centered_top(sprite: np.ndarray, frame_w: int, center_y: int) -> tuple[int, int]:
    """Top left position that centres a sprite horizontally."""
    left = (frame_w - sprite.shape[1]) // 2
    top = int(center_y - sprite.shape[0] / 2)
    return left, top


def end_card(title: str, frame_w: int, frame_h: int) -> np.ndarray:
    """The finished card: the painting title over the signature, and nothing else."""
    frame = np.empty((frame_h, frame_w, 3), np.uint8)
    frame[:] = END_BG
    max_w = frame_w - 160
    title_size = 84 if frame_h > frame_w else 72
    title_sprite = None
    for size in range(title_size, 47, -2):
        sprite = text_sprite([title], font(size, "Medium"), max_w)
        if sprite.shape[1] <= max_w:
            title_sprite = sprite
            break
    if title_sprite is None:
        title_sprite = text_sprite([title], font(48, "Medium"), max_w)
    signature = text_sprite([SIGNATURE], font(40 if frame_h > frame_w else 36, "Regular"), max_w)
    gap = 28 if frame_h > frame_w else 22
    block_h = title_sprite.shape[0] + gap + signature.shape[0]
    top = (frame_h - block_h) // 2
    blit(frame, title_sprite, (frame_w - title_sprite.shape[1]) // 2, top, 1.0)
    blit(
        frame,
        signature,
        (frame_w - signature.shape[1]) // 2,
        top + title_sprite.shape[0] + gap,
        1.0,
    )
    return frame


def ensure_sprite_fits(sprite: np.ndarray, max_w: int, max_h: int, what: str) -> None:
    """Raise if a text sprite is too big for its space."""
    if sprite.shape[1] > max_w or sprite.shape[0] > max_h:
        raise ValidationError(
            f"The {what} does not fit on screen without cutting off words. "
            "Shorten that line in the caption file, or split it with ' / '."
        )
