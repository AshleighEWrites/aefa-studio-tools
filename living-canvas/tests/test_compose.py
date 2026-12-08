"""Frames are the painting's own pixels, padded, then revealed."""

import numpy as np

from living_canvas.compose import Composer, scale_painting
from living_canvas.constants import LABEL, SIGNATURE
from living_canvas.typeface import end_card


def _rgb() -> np.ndarray:
    image = np.zeros((180, 300, 3), np.uint8)
    image[:80] = (240, 180, 130)
    image[100:130] = (110, 108, 90)
    image[140:] = (30, 28, 24)
    image[145:165, 40:100] = (190, 50, 80)
    return image


def test_cover_and_hold_match_the_scaled_painting():
    rgb = _rgb()
    composer = Composer(rgb, ["The sky illuminates."], "Demo", "landscape")
    assert composer.hold_crop_max_abs() == 0
    cover, _ops = composer.compose(0.4)
    box = composer.layout
    crop = cover[box.py : box.py + box.ph, box.px : box.px + box.pw]
    assert crop.shape == (box.ph, box.pw, 3)
    assert np.array_equal(crop, scale_painting(rgb, box.pw, box.ph))
    assert box.aspect_error(rgb.shape[1], rgb.shape[0]) <= 0.01


def test_end_card_is_the_title_and_signature_only():
    composer = Composer(_rgb(), ["The sky illuminates."], "Demo", "portrait")
    frame, _ops = composer.compose(47.0)
    assert composer.end_title == "Demo"
    assert composer.end_signature == SIGNATURE
    assert np.array_equal(frame, end_card("Demo", composer.layout.frame_w, composer.layout.frame_h))
    assert not np.array_equal(frame, end_card("Other Title", composer.layout.frame_w, composer.layout.frame_h))


def test_label_shows_during_the_build_and_not_on_the_cover():
    composer = Composer(_rgb(), ["The sky illuminates."], "Demo", "landscape")
    cover, _ = composer.compose(0.4)
    build, _ = composer.compose(12.0)
    y = composer.layout.label_center_y
    assert not np.array_equal(cover[y - 12 : y + 12], build[y - 12 : y + 12])
    # The label sprite was drawn from the approved words.
    assert LABEL == "how the layers build"
