"""Build each frame from the painting's own pixels.

A frame is paper, plus a rectangle of the painting revealed left to right.
Nothing is tinted, warped, or invented. The held painting is the scaled source.
"""

from __future__ import annotations

import cv2
import numpy as np

from living_canvas.constants import (
    BLANK,
    BLANK_END,
    COVER_END,
    DURATION_S,
    END_CARD_START,
    FPS,
    HOLD_END,
    HOLD_START,
    LABEL,
    N_FRAMES,
    SIGNATURE,
    SURROUND,
)
from living_canvas.layout import Layout, layout_for
from living_canvas.segment import layer_counts, reveal_fields, segment
from living_canvas.timeline import Caption, caption_opacity, plan_captions
from living_canvas.typeface import blit, centered_top, end_card, ensure_sprite_fits, font, text_sprite


def scale_painting(rgb: np.ndarray, pw: int, ph: int) -> np.ndarray:
    """Uniform scale. Area-average when shrinking, cubic when growing."""
    height, width = rgb.shape[:2]
    if (width, height) == (pw, ph):
        return np.ascontiguousarray(rgb)
    if pw <= width and ph <= height:
        interp = cv2.INTER_AREA
    elif pw >= width and ph >= height:
        interp = cv2.INTER_CUBIC
    else:
        interp = cv2.INTER_AREA
    scaled = cv2.resize(rgb, (pw, ph), interpolation=interp)
    return np.ascontiguousarray(scaled)


class Composer:
    """Everything needed to draw one format of one painting."""

    def __init__(self, rgb: np.ndarray, lines: list[str], title: str, format_name: str):
        """Prepare the composer for one painting and its captions."""
        self.source = rgb
        self.source_h, self.source_w = rgb.shape[:2]
        self.title = title
        self.format_name = format_name
        self.layout: Layout = layout_for(format_name, self.source_w, self.source_h)
        self.painting = scale_painting(rgb, self.layout.pw, self.layout.ph)
        self.labels = segment(self.painting)
        self.layer_counts = layer_counts(self.labels)
        self.t0, self.ramp = reveal_fields(self.labels)
        self.captions: list[Caption] = plan_captions(lines)
        self.end_title = title
        self.end_signature = SIGNATURE
        self.full_counts: list[int] = []

        box = self.layout
        self.full_frame = _paper(box.frame_h, box.frame_w, SURROUND)
        self.full_frame[box.py : box.py + box.ph, box.px : box.px + box.pw] = self.painting
        self.blank_frame = _paper(box.frame_h, box.frame_w, SURROUND)
        blank_px = np.empty_like(self.painting)
        blank_px[:] = BLANK
        self.blank_frame[box.py : box.py + box.ph, box.px : box.px + box.pw] = blank_px
        self._blank_colour = np.array(BLANK, np.uint8)

        self._label = text_sprite([LABEL], font(box.label_font_px, "Medium"), box.pw)
        ensure_sprite_fits(self._label, box.frame_w - 32, box.py - 4, "label")
        self._label_xy = centered_top(self._label, box.frame_w, box.label_center_y)

        cap_max_w = min(box.pw, box.frame_w - 80)
        cap_max_h = box.caption_bottom - box.caption_top
        self._caption_sprites = []
        face = font(box.caption_font_px, "Medium")
        for caption in self.captions:
            sprite = text_sprite([caption.text], face, cap_max_w)
            ensure_sprite_fits(sprite, cap_max_w + face.size // 2, cap_max_h, "caption")
            band_center = (box.caption_top + box.caption_bottom) / 2
            self._caption_sprites.append((sprite, centered_top(sprite, box.frame_w, band_center)))

        self.end_frame = end_card(title, box.frame_w, box.frame_h)
        self._paint_f = self.painting.astype(np.float32)
        self._blank_f = np.array(BLANK, np.float32)

        hold = self.full_frame.copy()
        blit(hold, self._label, self._label_xy[0], self._label_xy[1], 1.0)
        self.hold_frame = hold

    def compose(self, t: float) -> tuple[np.ndarray, list[float]]:
        """Return the frame at time t and the caption opacities that were used."""
        if t < COVER_END:
            return self.full_frame.copy(), [0.0] * len(self.captions)
        if t < BLANK_END:
            k = _smooth((t - COVER_END) / (BLANK_END - COVER_END))
            return cv2.addWeighted(self.full_frame, 1.0 - k, self.blank_frame, k, 0), [
                0.0
            ] * len(self.captions)
        if t < HOLD_START:
            frame = self.blank_frame.copy()
            frame[self._slice] = self._revealed(t)
            self._draw_label(frame, 1.0)
            ops = self._draw_captions(frame, t)
            return frame, ops
        if t < HOLD_END:
            frame = self.hold_frame.copy()
            ops = self._draw_captions(frame, t)
            return frame, ops
        if t < END_CARD_START:
            k = _smooth((t - HOLD_END) / (END_CARD_START - HOLD_END))
            return cv2.addWeighted(self.hold_frame, 1.0 - k, self.end_frame, k, 0), [
                0.0
            ] * len(self.captions)
        return self.end_frame.copy(), [0.0] * len(self.captions)

    def frames(self, on_progress=None):
        """Yield each frame of the video in order."""
        self.full_counts = [0] * len(self.captions)
        for fi in range(N_FRAMES):
            t = fi / FPS
            frame, ops = self.compose(t)
            for i, opacity in enumerate(ops):
                if opacity >= 1.0:
                    self.full_counts[i] += 1
            if on_progress is not None and fi % 150 == 0:
                on_progress(t)
            yield frame
        if on_progress is not None:
            on_progress(DURATION_S)

    def hold_crop_max_abs(self) -> int:
        """0 when the held painting rectangle is the scaled source, unaltered."""
        frame, _ = self.compose(HOLD_START + 0.5)
        crop = frame[self._slice]
        delta = np.abs(crop.astype(np.int16) - self.painting.astype(np.int16))
        return int(delta.max())

    @property
    def _slice(self):
        """The painting rectangle inside the frame."""
        box = self.layout
        return slice(box.py, box.py + box.ph), slice(box.px, box.px + box.pw)

    def _revealed(self, t: float) -> np.ndarray:
        """How far the left to right reveal has gone at time t."""
        alpha = np.clip((t - self.t0) / self.ramp, 0.0, 1.0)
        alpha = alpha * alpha * (3.0 - 2.0 * alpha)
        pix = self._blank_f * (1.0 - alpha[..., None]) + self._paint_f * alpha[..., None]
        out = np.rint(pix).astype(np.uint8)
        done = alpha >= 1.0
        waiting = alpha <= 0.0
        out[done] = self.painting[done]
        out[waiting] = self._blank_colour
        return out

    def _draw_label(self, frame: np.ndarray, opacity: float) -> None:
        """Draw the small label above the canvas."""
        blit(frame, self._label, self._label_xy[0], self._label_xy[1], opacity)

    def _draw_captions(self, frame: np.ndarray, t: float) -> list[float]:
        """Draw the captions visible at time t and return their opacities."""
        ops: list[float] = []
        for caption, (sprite, (left, top)) in zip(self.captions, self._caption_sprites):
            opacity = caption_opacity(t, caption)
            ops.append(opacity)
            if opacity > 0.0:
                blit(frame, sprite, left, top, opacity)
        return ops


def cover_still(rgb: np.ndarray, title: str) -> tuple[np.ndarray, Layout]:
    """Landscape still of the finished painting with the title and signature."""
    source_h, source_w = rgb.shape[:2]
    box = layout_for("landscape", source_w, source_h)
    painting = scale_painting(rgb, box.pw, box.ph)
    frame = _paper(box.frame_h, box.frame_w, SURROUND)
    frame[box.py : box.py + box.ph, box.px : box.px + box.pw] = painting
    max_w = min(box.pw, box.frame_w - 120)
    max_h = box.caption_bottom - box.caption_top
    title_sprite = text_sprite([title], font(54, "Medium"), max_w)
    signature = text_sprite([SIGNATURE], font(32, "Regular"), max_w)
    gap = 12
    block_h = title_sprite.shape[0] + gap + signature.shape[0]
    if title_sprite.shape[1] > max_w + 8 or block_h > max_h:
        title_sprite = text_sprite([title], font(42, "Medium"), max_w)
        block_h = title_sprite.shape[0] + gap + signature.shape[0]
    ensure_sprite_fits(title_sprite, max_w + 8, max_h, "cover title")
    top = box.caption_top + max(0, (max_h - block_h) // 2)
    blit(frame, title_sprite, (box.frame_w - title_sprite.shape[1]) // 2, top, 1.0)
    blit(
        frame,
        signature,
        (box.frame_w - signature.shape[1]) // 2,
        top + title_sprite.shape[0] + gap,
        1.0,
    )
    return frame, box


def _paper(height: int, width: int, colour: tuple[int, int, int]) -> np.ndarray:
    """A blank frame filled with one paper colour."""
    frame = np.empty((height, width, 3), np.uint8)
    frame[:] = colour
    return frame


def _smooth(x: float) -> float:
    """Smoothstep easing from 0 to 1."""
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)
