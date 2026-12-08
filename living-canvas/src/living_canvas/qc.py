"""The gate. A run fails when any measured check misses.

Caption times are counted from the frames the renderer actually drew.
Fade in and fade out are not part of the full-visibility time.
The held painting is compared with the source after the same uniform scale.
"""

from __future__ import annotations

import math
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from living_canvas.compose import Composer, scale_painting
from living_canvas.constants import (
    CAPTION_FADE_S,
    DURATION_S,
    END_CARD_START,
    FPS,
    LABEL,
    MAX_ABS_MEAN_DELTA,
    MAX_ASPECT_ERROR,
    MAX_DECODED_MAE,
    MAX_DURATION_ERROR_S,
    MAX_RING_MEAN_ABS,
    MIN_FULL_VISIBLE_S,
    SIGNATURE,
    SURROUND,
)
from living_canvas.media import extract_frames, probe_video
from living_canvas.typeface import end_card


@dataclass
class CaptionMeasure:
    """Measured on screen time for one caption."""
    index: int
    text: str
    t0: float
    t1: float
    fade_s: float
    full_visible_s: float
    fully_visible_frames: int


@dataclass
class Measurements:
    """Everything measured about one rendered video."""
    video: str
    format_name: str
    width: int
    height: int
    duration_s: float
    expected_width: int
    expected_height: int
    expected_duration_s: float
    source_width: int
    source_height: int
    box_x: int
    box_y: int
    box_w: int
    box_h: int
    painting_frames: int
    captions: list[CaptionMeasure]
    end_title: str
    end_signature: str
    expected_title: str
    expected_signature: str
    preencode_max_abs: int
    decoded_mae: tuple[float, float, float]
    decoded_mean_delta: tuple[float, float, float]
    decoded_psnr: float
    cover_decoded_mae: tuple[float, float, float]
    cover_decoded_mean_delta: tuple[float, float, float]
    end_card_mae: tuple[float, float, float]
    end_card_mean_delta: tuple[float, float, float]
    ring_mean_abs: float
    music_path: str | None
    silent: bool
    layers: dict[str, int]
    label: str
    has_audio: bool = True


@dataclass
class GateResult:
    """PASS or FAIL with the list of failed checks."""
    passed: bool
    failures: list[str] = field(default_factory=list)

    @property
    def gate(self) -> str:
        """PASS or FAIL as text."""
        return "PASS" if self.passed else "FAIL"


def evaluate(m: Measurements) -> GateResult:
    """Compare the measurements with the rules and return the result."""
    failures: list[str] = []
    if m.width != m.expected_width or m.height != m.expected_height:
        failures.append(
            f"Output size is {m.width}x{m.height}. "
            f"It must be {m.expected_width}x{m.expected_height}."
        )
    if abs(m.duration_s - m.expected_duration_s) > MAX_DURATION_ERROR_S:
        failures.append(
            f"Duration is {m.duration_s:.3f} s. It must be {m.expected_duration_s:.1f} s."
        )
    aspect_err = aspect_error(m.source_width, m.source_height, m.box_w, m.box_h)
    if aspect_err > MAX_ASPECT_ERROR:
        failures.append(
            f"Painting aspect error is {aspect_err * 100:.3f}% across {m.painting_frames} frames. "
            f"The limit is {MAX_ASPECT_ERROR * 100:.1f}%. The painting must be padded, not stretched."
        )
    for cap in m.captions:
        if cap.full_visible_s + 1e-9 < MIN_FULL_VISIBLE_S:
            failures.append(
                f"Caption {cap.index} is fully visible for {cap.full_visible_s:.3f} s "
                f"(needs at least {MIN_FULL_VISIBLE_S:.1f} s, not counting fades). "
                f"Text: {cap.text}"
            )
    if m.end_title != m.expected_title or m.end_signature != m.expected_signature:
        failures.append(
            "End card text is "
            f"'{m.end_title}' / '{m.end_signature}'. "
            f"It must be '{m.expected_title}' / '{m.expected_signature}'."
        )
    if m.expected_signature != SIGNATURE:
        failures.append(f"Signature must be '{SIGNATURE}'.")
    if m.preencode_max_abs != 0:
        failures.append(
            "The held painting was altered before encoding "
            f"(largest channel difference {m.preencode_max_abs})."
        )
    _check_color("Held painting", m.decoded_mae, m.decoded_mean_delta, failures)
    _check_color("Opening painting", m.cover_decoded_mae, m.cover_decoded_mean_delta, failures)
    _check_color("End card", m.end_card_mae, m.end_card_mean_delta, failures)
    if m.ring_mean_abs > MAX_RING_MEAN_ABS:
        failures.append(
            f"The paper margin around the painting is off by {m.ring_mean_abs:.2f} levels. "
            "The painting rectangle does not match the frame."
        )
    if not m.has_audio:
        failures.append("The video file has no audio track.")
    return GateResult(passed=not failures, failures=failures)


def aspect_error(source_w: int, source_h: int, box_w: int, box_h: int) -> float:
    """Relative aspect ratio error of the placed painting."""
    source = source_w / source_h
    return abs((box_w / box_h) - source) / source


def color_stats(actual: np.ndarray, expected: np.ndarray) -> tuple[tuple[float, float, float], tuple[float, float, float], float]:
    """Mean absolute colour difference between two frames."""
    if actual.shape != expected.shape:
        raise ValueError(f"Shape mismatch: {actual.shape} vs {expected.shape}")
    delta = actual.astype(np.float32) - expected.astype(np.float32)
    mae = tuple(float(x) for x in np.mean(np.abs(delta), axis=(0, 1)))
    mean = tuple(float(x) for x in np.mean(delta, axis=(0, 1)))
    mse = float(np.mean(delta * delta))
    psnr = math.inf if mse <= 0 else 10.0 * math.log10((255.0 * 255.0) / mse)
    return mae, mean, float(psnr)


def _check_color(name: str, mae, mean, failures: list[str]) -> None:
    """Add a failure if the colour difference is too large."""
    if any(channel > MAX_DECODED_MAE for channel in mae):
        rendered = ", ".join(f"{c:.2f}" for c in mae)
        failures.append(
            f"{name} mean absolute error per channel is {rendered} "
            f"(limit {MAX_DECODED_MAE:.1f}). The picture does not match the source."
        )
    if any(abs(channel) > MAX_ABS_MEAN_DELTA for channel in mean):
        rendered = ", ".join(f"{c:.2f}" for c in mean)
        failures.append(
            f"{name} colour shift (mean delta per channel) is {rendered} "
            f"(limit ±{MAX_ABS_MEAN_DELTA:.1f}). The picture looks tinted."
        )


def measure_video(
    video: Path,
    composer: Composer,
    *,
    music_path: str | None,
    silent: bool,
    work_dir: Path,
) -> Measurements:
    """Read the file back and measure it. This is what the report records."""
    info = probe_video(video)
    box = composer.layout
    hold_t = 41.0
    cover_t = 0.5
    end_t = (END_CARD_START + DURATION_S) / 2
    indices = [int(round(t * FPS)) for t in (cover_t, hold_t, end_t)]
    grab_dir = work_dir / f".qc-{box.format_name}"
    if grab_dir.exists():
        shutil.rmtree(grab_dir)
    try:
        paths = extract_frames(video, indices, grab_dir)
        cover = _load_png(paths[0])
        hold = _load_png(paths[1])
        ending = _load_png(paths[2])
    finally:
        if grab_dir.exists():
            shutil.rmtree(grab_dir, ignore_errors=True)

    sl = (slice(box.py, box.py + box.ph), slice(box.px, box.px + box.pw))
    reference = scale_painting(composer.source, box.pw, box.ph)
    cover_mae, cover_mean, _ = color_stats(cover[sl], reference)
    hold_mae, hold_mean, hold_psnr = color_stats(hold[sl], reference)
    expected_end = end_card(composer.end_title, box.frame_w, box.frame_h)
    end_mae, end_mean, _ = color_stats(ending, expected_end)
    ring = _ring_error(cover, box)

    counts = composer.full_counts
    captions = []
    for i, caption in enumerate(composer.captions):
        frames = counts[i] if i < len(counts) else 0
        captions.append(
            CaptionMeasure(
                index=i + 1,
                text=caption.text,
                t0=caption.t0,
                t1=caption.t1,
                fade_s=CAPTION_FADE_S,
                full_visible_s=frames / FPS,
                fully_visible_frames=frames,
            )
        )

    # Frames before the end card still show the painting rectangle.
    painting_frames = sum(1 for fi in range(int(round(DURATION_S * FPS))) if (fi / FPS) < END_CARD_START)

    return Measurements(
        video=str(video),
        format_name=box.format_name,
        width=info["width"],
        height=info["height"],
        duration_s=info["duration"],
        expected_width=box.frame_w,
        expected_height=box.frame_h,
        expected_duration_s=DURATION_S,
        source_width=composer.source_w,
        source_height=composer.source_h,
        box_x=box.px,
        box_y=box.py,
        box_w=box.pw,
        box_h=box.ph,
        painting_frames=painting_frames,
        captions=captions,
        end_title=composer.end_title,
        end_signature=composer.end_signature,
        expected_title=composer.title,
        expected_signature=SIGNATURE,
        preencode_max_abs=composer.hold_crop_max_abs(),
        decoded_mae=hold_mae,
        decoded_mean_delta=hold_mean,
        decoded_psnr=hold_psnr,
        cover_decoded_mae=cover_mae,
        cover_decoded_mean_delta=cover_mean,
        end_card_mae=end_mae,
        end_card_mean_delta=end_mean,
        ring_mean_abs=ring,
        music_path=music_path,
        silent=silent,
        layers=dict(composer.layer_counts),
        label=LABEL,
        has_audio=bool(info["has_audio"]),
    )


def _load_png(path: Path) -> np.ndarray:
    """Load a PNG frame as an RGB array."""
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        return np.asarray(rgb, dtype=np.uint8)


def _ring_error(frame: np.ndarray, box) -> float:
    """How far the margin just outside the painting is from the paper colour."""
    x0, y0 = box.px, box.py
    x1, y1 = box.px + box.pw, box.py + box.ph
    strips = (
        frame[y0:y1, x0 - 4 : x0 - 1],
        frame[y0:y1, x1 + 1 : x1 + 4],
        frame[y0 - 4 : y0 - 1, x0:x1],
        frame[y1 + 1 : y1 + 4, x0:x1],
    )
    paper = np.array(SURROUND, np.float32)
    worst = 0.0
    for strip in strips:
        if strip.size == 0:
            return 999.0
        err = float(np.mean(np.abs(strip.astype(np.float32) - paper)))
        worst = max(worst, err)
    return worst
