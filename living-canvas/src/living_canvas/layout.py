"""Place the painting in a 16:9 or 9:16 frame without stretching it.

The painting keeps its own aspect ratio. Extra frame is paper-coloured padding.
"""

from __future__ import annotations

from dataclasses import dataclass

from living_canvas.constants import LANDSCAPE, MAX_ASPECT_ERROR, PORTRAIT
from living_canvas.errors import ValidationError


@dataclass(frozen=True)
class Layout:
    """Where the painting sits inside one output frame."""
    format_name: str
    frame_w: int
    frame_h: int
    px: int
    py: int
    pw: int
    ph: int
    caption_top: int
    caption_bottom: int
    label_center_y: int
    caption_font_px: int
    label_font_px: int

    @property
    def source_box_aspect(self) -> float:
        """Aspect ratio of the painting box in the frame."""
        return self.pw / self.ph

    def aspect_error(self, source_w: int, source_h: int) -> float:
        """Relative aspect ratio error of the placed painting."""
        source = source_w / source_h
        return abs(self.pw / self.ph - source) / source


def layout_for(format_name: str, source_w: int, source_h: int) -> Layout:
    """Fit the painting into the chosen frame without stretching it."""
    if source_w < 2 or source_h < 2:
        raise ValidationError("Painting image is too small.")
    if format_name == "landscape":
        frame_w, frame_h = LANDSCAPE
        margin_x = 64
        label_block = 56
        gap_after_label = 12
        gap_before_caption = 28
        caption_band = 132
        caption_font = 36
        label_font = 30
    elif format_name == "portrait":
        frame_w, frame_h = PORTRAIT
        margin_x = 60
        label_block = 64
        gap_after_label = 16
        gap_before_caption = 40
        caption_band = 180
        caption_font = 40
        label_font = 34
    else:
        raise ValidationError(f"Unknown format: {format_name}")

    max_w = frame_w - 2 * margin_x
    max_h = frame_h - (label_block + gap_after_label + gap_before_caption + caption_band + 24)
    pw, ph = _fit(source_w, source_h, max_w, max_h)
    group_h = label_block + gap_after_label + ph + gap_before_caption + caption_band
    top = max(12, (frame_h - group_h) // 2)
    # Keep the caption band on the frame if centering would push it off.
    if top + group_h > frame_h - 12:
        top = max(12, frame_h - 12 - group_h)
    py = top + label_block + gap_after_label
    px = (frame_w - pw) // 2
    caption_top = py + ph + gap_before_caption
    caption_bottom = caption_top + caption_band
    label_center_y = top + label_block // 2

    layout = Layout(
        format_name=format_name,
        frame_w=frame_w,
        frame_h=frame_h,
        px=px,
        py=py,
        pw=pw,
        ph=ph,
        caption_top=caption_top,
        caption_bottom=caption_bottom,
        label_center_y=label_center_y,
        caption_font_px=caption_font,
        label_font_px=label_font,
    )
    _check(layout, source_w, source_h)
    return layout


def _fit(source_w: int, source_h: int, max_w: int, max_h: int) -> tuple[int, int]:
    """Largest size with the source aspect ratio inside the given box."""
    aspect = source_w / source_h
    if max_w / max_h >= aspect:
        ph = max_h
        pw = int(round(ph * aspect))
    else:
        pw = max_w
        ph = int(round(pw / aspect))
    pw = int(np_clip_size(pw, 2, max_w))
    ph = int(np_clip_size(ph, 2, max_h))
    best = (pw, ph, _error(pw, ph, aspect))
    for dw in range(-4, 5):
        for dh in range(-4, 5):
            cw, ch = pw + dw, ph + dh
            if cw < 2 or ch < 2 or cw > max_w or ch > max_h:
                continue
            err = _error(cw, ch, aspect)
            if err < best[2]:
                best = (cw, ch, err)
    if best[2] > MAX_ASPECT_ERROR:
        raise ValidationError(
            "Could not place this painting in the frame without stretching it."
        )
    return best[0], best[1]


def _error(pw: int, ph: int, aspect: float) -> float:
    """Relative aspect ratio error."""
    return abs(pw / ph - aspect) / aspect


def np_clip_size(value: int, low: int, high: int) -> int:
    """Clamp a pixel size between low and high."""
    return max(low, min(high, value))


def _check(layout: Layout, source_w: int, source_h: int) -> None:
    """Raise if the placed painting is stretched beyond the allowed error."""
    if layout.aspect_error(source_w, source_h) > MAX_ASPECT_ERROR:
        raise ValidationError(
            "Could not place this painting in the frame without stretching it."
        )
    if layout.px < 8 or layout.py < 8:
        raise ValidationError("The painting does not fit in the frame with enough margin.")
    if layout.px + layout.pw > layout.frame_w - 8:
        raise ValidationError("The painting does not fit in the frame with enough margin.")
    if layout.py + layout.ph > layout.frame_h - 8:
        raise ValidationError("The painting does not fit in the frame with enough margin.")
    if layout.caption_top < layout.py + layout.ph + 8:
        raise ValidationError("Captions would cover the painting.")
    if layout.caption_bottom > layout.frame_h - 8:
        raise ValidationError("Captions would run off the bottom of the frame.")
    if layout.label_center_y + 24 > layout.py:
        raise ValidationError("The layer label would cover the painting.")
