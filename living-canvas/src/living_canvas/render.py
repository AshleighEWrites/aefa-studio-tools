"""Render both formats, then run the gate on each video."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from living_canvas.compose import Composer, cover_still, scale_painting
from living_canvas.constants import DURATION_S, FPS
from living_canvas.errors import RenderError
from living_canvas.media import encode_stream
from living_canvas.qc import evaluate, measure_video
from living_canvas.report import report_dict, write_reports

_TAGS = {
    "landscape": "landscape-16x9",
    "portrait": "portrait-9x16",
}


def slugify(title: str) -> str:
    """Turn a title into a safe file name."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-").lower()
    return (slug or "painting")[:60]


def render_run(
    rgb: np.ndarray,
    lines: list[str],
    title: str,
    out_dir: Path,
    formats: list[str],
    music: Path | None,
) -> int:
    """Render every requested format and check each one."""
    slug = slugify(title)
    cover_path = out_dir / f"{slug}-cover.png"
    _write_cover(rgb, title, cover_path)
    print(f"Cover image: {cover_path}", flush=True)

    failures = 0
    written: list[Path] = [cover_path]
    for format_name in formats:
        tag = _TAGS[format_name]
        stem = out_dir / f"{slug}-{tag}"
        video = stem.with_suffix(".mp4")
        label = "landscape 16:9" if format_name == "landscape" else "portrait 9:16"
        print(f"\nRendering {label}...", flush=True)
        composer = Composer(rgb, lines, title, format_name)

        def progress(t: float, label: str = label) -> None:
            """Print render progress for one format."""
            print(f"  {label}  {t:5.1f} / {DURATION_S:.1f} s", flush=True)

        encode_stream(
            composer.frames(on_progress=progress),
            composer.layout.frame_w,
            composer.layout.frame_h,
            FPS,
            DURATION_S,
            video,
            music,
        )
        print(f"Checking {label}...", flush=True)
        measurements = measure_video(
            video,
            composer,
            music_path=str(music) if music else None,
            silent=music is None,
            work_dir=out_dir,
        )
        result = evaluate(measurements)
        json_path, text_path = write_reports(stem, measurements, result)
        written.extend([video, json_path, text_path])
        _print_summary(label, report_dict(measurements, result))
        if not result.passed:
            failures += 1
            print(f"QC FAIL: {label}", file=sys.stderr, flush=True)
            for item in result.failures:
                print(f"- {item}", file=sys.stderr, flush=True)

    print("\nWrote:", flush=True)
    for path in written:
        print(f"  {path}", flush=True)
    if failures:
        print(
            f"\n{failures} video(s) failed the check. The files were still written so you can look.",
            file=sys.stderr,
            flush=True,
        )
        return 4
    print("\nEvery check passed.", flush=True)
    return 0


def _write_cover(rgb: np.ndarray, title: str, path: Path) -> None:
    """Write the cover image with the title."""
    frame, box = cover_still(rgb, title)
    crop = frame[box.py : box.py + box.ph, box.px : box.px + box.pw]
    reference = scale_painting(rgb, box.pw, box.ph)
    delta = np.abs(crop.astype(np.int16) - reference.astype(np.int16))
    if int(delta.max()) != 0:
        raise RenderError("The cover image changed the painting pixels. This is a bug.")
    Image.fromarray(frame, "RGB").save(path, format="PNG", optimize=True)


def _print_summary(label: str, data: dict) -> None:
    """Print the check summary for one video."""
    hold = data["final_hold"]
    print(f"  {data['gate']}  {label}", flush=True)
    print(
        f"  captions fully visible: {data['caption_rule']['measured_min_full_visible_s']:.3f} s minimum"
        f" (need {data['caption_rule']['min_full_visible_s']:.1f} s)",
        flush=True,
    )
    print(
        f"  aspect error: {data['painting']['aspect_error'] * 100:.4f}%"
        f" across {data['painting']['painting_frames']} painting frames",
        flush=True,
    )
    mae = " ".join(f"{v:.3f}" for v in hold["decoded_mae_rgb"])
    shift = " ".join(f"{v:.3f}" for v in hold["decoded_mean_delta_rgb"])
    print(f"  held painting mean absolute error RGB: {mae}", flush=True)
    print(f"  held painting colour shift RGB: {shift}", flush=True)
    end = data["end_card"]
    print(f"  end card: {end['title']} / {end['signature']}", flush=True)
    print(f"  {data['music']['note']}", flush=True)
