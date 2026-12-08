"""Split a painting into reveal layers by colour and luminance.

Labels decide *when* a real pixel is shown. They never change the pixel.
Classification uses a lightly blurred copy so camera noise does not speckle
the mask. The pixels that go on screen are the sharp original.
"""

from __future__ import annotations

import cv2
import numpy as np

from living_canvas.constants import STAGES

# Label ids follow STAGES, which is also the reveal order.
SKY = 0
GROUND_LO = 1
GROUND_MID = 2
GROUND_HI = 3
DARK = 4
RED = 5
ORANGE = 6
YELLOW = 7
GREEN = 8
BLUE = 9
LIGHT = 10
FINISH = 11


def segment(rgb: np.ndarray) -> np.ndarray:
    """Return a uint8 label map, one id per painting pixel, in reveal order."""
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("segment() expects an RGB uint8 image")
    height, width = rgb.shape[:2]
    sample = cv2.GaussianBlur(rgb, (0, 0), 1.2)
    hsv = cv2.cvtColor(sample, cv2.COLOR_RGB2HSV)
    hue = hsv[..., 0].astype(np.float32) * 2.0
    sat = hsv[..., 1].astype(np.float32) / 255.0
    val = hsv[..., 2].astype(np.float32) / 255.0
    yy = (np.arange(height, dtype=np.float32) / max(height - 1, 1))[:, None]

    top = np.broadcast_to(yy <= 0.22, (height, width))
    sky_rgb = np.median(sample[top], axis=0).astype(np.float32)
    sky_hue = float(np.median(hue[top]))
    sky_val = float(np.median(val[top]))
    sky_sat = float(np.median(sat[top]))
    has_sky = sky_val >= 0.45 and sky_sat >= 0.08

    hue_d = np.abs(hue - sky_hue)
    hue_d = np.minimum(hue_d, 360.0 - hue_d)
    rgb_d = np.linalg.norm(sample.astype(np.float32) - sky_rgb, axis=2)

    dark = val < 0.42
    # Pale marks and yellow light stay out of the sky so they can glow in later.
    pale = (val > 0.80) & (sat < 0.30)
    yellow_light = (
        (hue >= 42.0)
        & (hue <= 78.0)
        & (val > 0.70)
        & (sat >= 0.15)
        & (sat <= 0.70)
        & (hue_d > 18.0)
    )
    sky = (
        has_sky
        & (yy < 0.70)
        & ~dark
        & ~pale
        & (val > 0.45)
        & (((hue_d <= 20.0) & (sat > 0.12) & (sat < 0.85)) | (rgb_d < 40.0))
    )
    light = (pale | yellow_light) & ~sky & ~dark

    ground = (
        (yy >= 0.52)
        & ~dark
        & ~light
        & ~sky
        & (sat < 0.50)
        & (val >= 0.42)
        & (val < 0.82)
    )
    ground_lo = ground & (yy >= 0.84)
    ground_mid = ground & (yy >= 0.68) & (yy < 0.84)
    ground_hi = ground & (yy < 0.68)

    chromatic = sat >= 0.30
    reds = chromatic & ((hue < 16.0) | (hue >= 280.0))
    oranges = chromatic & (hue >= 16.0) & (hue < 42.0)
    yellows = chromatic & (hue >= 42.0) & (hue < 70.0)
    greens = chromatic & (hue >= 70.0) & (hue < 165.0)
    blues = chromatic & (hue >= 165.0) & (hue < 280.0)

    labels = np.full((height, width), FINISH, np.uint8)
    # Later writes win, so the earliest reveal layer is applied last.
    for mask, index in (
        (reds, RED),
        (oranges, ORANGE),
        (yellows, YELLOW),
        (greens, GREEN),
        (blues, BLUE),
        (light, LIGHT),
        (dark, DARK),
        (ground_hi, GROUND_HI),
        (ground_mid, GROUND_MID),
        (ground_lo, GROUND_LO),
        (sky, SKY),
    ):
        labels[mask] = np.uint8(index)
    return labels


def layer_counts(labels: np.ndarray) -> dict[str, int]:
    """Count pixels in each reveal layer."""
    counts = {stage.name: 0 for stage in STAGES}
    flat = labels.ravel()
    for index, stage in enumerate(STAGES):
        counts[stage.name] = int(np.count_nonzero(flat == index))
    return counts


def reveal_fields(labels: np.ndarray, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    """Per-pixel start time and ramp length. The front moves left to right.

    The noise is only a timing offset, stretched sideways so the edge reads
    as horizontal strokes. It is not painted into the picture.
    """
    height, width = labels.shape
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((height, width)).astype(np.float32)
    noise = cv2.GaussianBlur(noise, (0, 0), sigmaX=45, sigmaY=2.5)
    noise = noise / (float(noise.std()) + 1e-6) * 0.07
    rows = rng.standard_normal((height, 1)).astype(np.float32)
    rows = cv2.GaussianBlur(rows, (0, 0), sigmaX=0.1, sigmaY=3)
    noise = noise + rows / (float(rows.std()) + 1e-6) * 0.05
    across = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    pos = np.clip(across * 0.86 + 0.02 + noise, 0.0, 1.0)

    t0 = np.empty((height, width), np.float32)
    ramp = np.empty((height, width), np.float32)
    for index, stage in enumerate(STAGES):
        mask = labels == index
        length = stage.duration
        t0[mask] = stage.start + 0.72 * length * pos[mask]
        ramp[mask] = 0.26 * length
    return t0, ramp
