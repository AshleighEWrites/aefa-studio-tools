"""Caption timing. Full visibility does not include the fade in or the fade out."""

from __future__ import annotations

from dataclasses import dataclass

from living_canvas.constants import (
    CAPTION_END,
    CAPTION_FADE_S,
    CAPTION_START,
    FPS,
    MIN_FULL_VISIBLE_S,
    N_FRAMES,
)
from living_canvas.errors import ValidationError


@dataclass(frozen=True)
class Caption:
    """One caption screen with its start and end time."""
    text: str
    t0: float
    t1: float

    @property
    def slot_s(self) -> float:
        """Length of the caption slot in seconds."""
        return self.t1 - self.t0


def plan_captions(lines: list[str]) -> list[Caption]:
    """Place the captions on the timeline so each is fully visible long enough."""
    if not lines:
        raise ValidationError("There are no captions to show.")
    window = CAPTION_END - CAPTION_START
    slot = window / len(lines)
    full = slot - 2 * CAPTION_FADE_S
    if full < MIN_FULL_VISIBLE_S:
        room = int(window // (MIN_FULL_VISIBLE_S + 2 * CAPTION_FADE_S))
        raise ValidationError(
            f"{len(lines)} captions cannot each stay fully on screen for "
            f"{MIN_FULL_VISIBLE_S:.1f} seconds. This video has room for {room} captions. "
            "Use a shorter set, or split lines across two videos."
        )
    captions = [
        Caption(text, CAPTION_START + i * slot, CAPTION_START + (i + 1) * slot)
        for i, text in enumerate(lines)
    ]
    counts = visible_frame_counts(captions)
    short = [
        (i + 1, count / FPS)
        for i, count in enumerate(counts)
        if count / FPS < MIN_FULL_VISIBLE_S
    ]
    if short:
        index, seconds = short[0]
        raise ValidationError(
            f"Caption {index} would only be fully visible for {seconds:.2f} s. "
            f"Each caption needs {MIN_FULL_VISIBLE_S:.1f} s, not counting fades."
        )
    return captions


def caption_opacity(t: float, caption: Caption, fade: float = CAPTION_FADE_S) -> float:
    """1.0 while the caption is fully held. The fades are a smooth ramp below 1."""
    if t < caption.t0 or t >= caption.t1:
        return 0.0
    if (t - caption.t0) >= fade - 1e-9 and (caption.t1 - t) >= fade - 1e-9:
        return 1.0
    ramp = min((t - caption.t0) / fade, (caption.t1 - t) / fade, 1.0)
    ramp = max(0.0, ramp)
    return ramp * ramp * (3.0 - 2.0 * ramp)


def visible_frame_counts(captions: list[Caption], n_frames: int = N_FRAMES, fps: int = FPS) -> list[int]:
    """How many rendered frames show each caption at full opacity (fade excluded)."""
    counts = [0] * len(captions)
    for fi in range(n_frames):
        t = fi / fps
        for i, caption in enumerate(captions):
            if caption_opacity(t, caption) >= 1.0:
                counts[i] += 1
    return counts
