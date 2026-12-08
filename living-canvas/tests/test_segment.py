"""Layers come from the real colours. The reveal moves left to right."""

import numpy as np

from living_canvas.segment import DARK, GREEN, LIGHT, RED, SKY, reveal_fields, segment


def _painting() -> np.ndarray:
    image = np.zeros((200, 320, 3), np.uint8)
    image[:70] = (240, 180, 130)  # peach sky
    image[110:145] = (120, 115, 90)  # muted lower band
    image[155:] = (24, 22, 18)  # dark shapes
    image[160:176, 30:80] = (200, 40, 80)  # a red flower
    image[162:176, 190:250] = (236, 230, 220)  # a pale mark
    image[112:130, 230:290] = (40, 140, 60)  # a green
    return image


def test_known_colours_land_in_the_right_layers():
    labels = segment(_painting())
    assert labels[30, 160] == SKY
    assert labels[190, 160] == DARK
    assert labels[168, 50] == RED
    assert labels[168, 220] == LIGHT
    assert labels[120, 250] == GREEN
    assert set(np.unique(labels)).issubset(set(range(12)))


def test_reveal_sweeps_left_to_right():
    labels = np.zeros((80, 240), np.uint8)  # all sky
    t0, ramp = reveal_fields(labels, seed=7)
    left = float(t0[:, :40].mean())
    right = float(t0[:, -40:].mean())
    assert left + 0.4 < right
    assert float(ramp.min()) > 0
