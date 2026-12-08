"""Full visibility is measured with the fades left out."""

import pytest

from living_canvas.constants import CAPTION_FADE_S, FPS, MIN_FULL_VISIBLE_S
from living_canvas.errors import ValidationError
from living_canvas.timeline import caption_opacity, plan_captions, visible_frame_counts


def test_fade_is_not_counted_in_the_hold():
    captions = plan_captions(["One quiet line.", "Another quiet line."])
    counts = visible_frame_counts(captions)
    for caption, count in zip(captions, counts):
        measured = count / FPS
        planned = caption.t1 - caption.t0 - 2 * CAPTION_FADE_S
        assert abs(measured - planned) < 0.05
        assert measured >= MIN_FULL_VISIBLE_S
        # A frame inside the fade is not full opacity.
        assert caption_opacity(caption.t0 + 0.1, caption) < 1.0
        assert caption_opacity(caption.t0 + CAPTION_FADE_S + 0.05, caption) == 1.0


def test_eight_captions_still_clear_three_seconds():
    lines = [f"Line number {i} stays up." for i in range(1, 9)]
    captions = plan_captions(lines)
    for seconds in (count / FPS for count in visible_frame_counts(captions)):
        assert seconds >= MIN_FULL_VISIBLE_S


def test_too_many_captions_fail_before_render():
    lines = [f"Line {i} is here now." for i in range(12)]
    with pytest.raises(ValidationError, match="3.0 seconds"):
        plan_captions(lines)
