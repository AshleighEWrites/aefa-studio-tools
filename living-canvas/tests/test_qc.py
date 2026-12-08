"""The gate fails loudly, and the report lists the measured numbers."""

from dataclasses import replace

import numpy as np

from living_canvas.constants import MIN_FULL_VISIBLE_S, SIGNATURE
from living_canvas.layout import layout_for
from living_canvas.qc import CaptionMeasure, Measurements, color_stats, evaluate
from living_canvas.report import report_dict, report_text


def _caption(seconds: float = 4.1) -> CaptionMeasure:
    return CaptionMeasure(
        index=1,
        text="The sky illuminates.",
        t0=2.5,
        t1=2.5 + seconds + 1.0,
        fade_s=0.5,
        full_visible_s=seconds,
        fully_visible_frames=int(round(seconds * 30)),
    )


def _ok() -> Measurements:
    box = layout_for("landscape", 2037, 1185)
    quiet = (0.4, 0.35, 0.42)
    shift = (0.05, -0.04, 0.02)
    return Measurements(
        video="/tmp/demo-landscape-16x9.mp4",
        format_name="landscape",
        width=1920,
        height=1080,
        duration_s=49.5,
        expected_width=box.frame_w,
        expected_height=box.frame_h,
        expected_duration_s=49.5,
        source_width=2037,
        source_height=1185,
        box_x=box.px,
        box_y=box.py,
        box_w=box.pw,
        box_h=box.ph,
        painting_frames=1335,
        captions=[_caption()],
        end_title="Demo",
        end_signature=SIGNATURE,
        expected_title="Demo",
        expected_signature=SIGNATURE,
        preencode_max_abs=0,
        decoded_mae=quiet,
        decoded_mean_delta=shift,
        decoded_psnr=48.0,
        cover_decoded_mae=quiet,
        cover_decoded_mean_delta=shift,
        end_card_mae=quiet,
        end_card_mean_delta=shift,
        ring_mean_abs=1.2,
        music_path=None,
        silent=True,
        layers={"sky": 100, "finish": 5},
        label="how the layers build",
        has_audio=True,
    )


def test_passing_gate_and_silent_report():
    result = evaluate(_ok())
    assert result.passed
    data = report_dict(_ok(), result)
    text = report_text(data)
    assert data["gate"] == "PASS"
    assert "No music file was provided. This video was rendered silent." in text
    assert "4.100 s" in text
    assert "how the layers build" in text
    assert "Demo" in text
    assert SIGNATURE in text
    assert data["captions"][0]["full_visible_s"] == 4.1
    assert data["final_hold"]["preencode_max_abs_diff"] == 0


def test_caption_shorter_than_three_seconds_fails():
    result = evaluate(replace(_ok(), captions=[_caption(2.999)]))
    assert not result.passed
    assert any("2.999" in item for item in result.failures)


def test_three_seconds_exactly_passes():
    assert evaluate(replace(_ok(), captions=[_caption(MIN_FULL_VISIBLE_S)])).passed


def test_stretch_fails_aspect():
    base = _ok()
    stretched = int(round(base.box_h * (base.source_width / base.source_height) * 1.02))
    result = evaluate(replace(base, box_w=stretched))
    assert not result.passed
    assert any("aspect" in item.lower() for item in result.failures)


def test_wrong_dimensions_fail():
    result = evaluate(replace(_ok(), width=1280, height=720))
    assert not result.passed
    assert any("1280x720" in item for item in result.failures)


def test_end_card_must_match_exactly():
    wrong_title = evaluate(replace(_ok(), end_title="Demo "))
    wrong_sign = evaluate(replace(_ok(), end_signature="Ashleigh Elizabeth"))
    assert not wrong_title.passed
    assert not wrong_sign.passed


def test_altered_or_tinted_pixels_fail():
    assert not evaluate(replace(_ok(), preencode_max_abs=2)).passed
    tinted = evaluate(replace(_ok(), decoded_mean_delta=(4.0, 0.1, 0.0)))
    assert not tinted.passed
    assert any("tint" in item.lower() or "shift" in item.lower() for item in tinted.failures)
    noisy = evaluate(replace(_ok(), decoded_mae=(9.0, 0.2, 0.2)))
    assert not noisy.passed


def test_color_stats_on_a_tint():
    ref = np.full((8, 8, 3), 100, np.uint8)
    tinted = ref.copy()
    tinted[..., 0] = 112
    mae, mean, _psnr = color_stats(tinted, ref)
    assert mae[0] == 12
    assert mean[0] == 12
    assert mean[1] == 0
