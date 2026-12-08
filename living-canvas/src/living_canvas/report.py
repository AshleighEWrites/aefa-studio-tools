"""JSON and plain-text QC reports. Both list the measured numbers."""

from __future__ import annotations

import json
from pathlib import Path

from living_canvas.constants import MAX_ASPECT_ERROR, MAX_DECODED_MAE, MAX_ABS_MEAN_DELTA, MIN_FULL_VISIBLE_S
from living_canvas.qc import GateResult, Measurements, aspect_error


def write_reports(path_stem: Path, measurements: Measurements, result: GateResult) -> tuple[Path, Path]:
    """Write the JSON and text reports next to the video."""
    payload = report_dict(measurements, result)
    json_path = path_stem.with_name(path_stem.name + "-qc.json")
    text_path = path_stem.with_name(path_stem.name + "-qc.txt")
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    text_path.write_text(report_text(payload), encoding="utf-8")
    return json_path, text_path


def report_dict(m: Measurements, result: GateResult) -> dict:
    """Build the JSON report."""
    err = aspect_error(m.source_width, m.source_height, m.box_w, m.box_h)
    source_aspect = m.source_width / m.source_height
    box_aspect = m.box_w / m.box_h
    if m.silent:
        music = {
            "provided": False,
            "note": "No music file was provided. This video was rendered silent.",
        }
    else:
        music = {"provided": True, "path": m.music_path, "note": f"Music file: {m.music_path}"}
    full_times = [c.full_visible_s for c in m.captions]
    return {
        "gate": result.gate,
        "failures": list(result.failures),
        "video": m.video,
        "format": "16:9" if m.format_name == "landscape" else "9:16",
        "format_name": m.format_name,
        "dimensions": {
            "width": m.width,
            "height": m.height,
            "expected_width": m.expected_width,
            "expected_height": m.expected_height,
        },
        "duration_s": round(m.duration_s, 4),
        "expected_duration_s": m.expected_duration_s,
        "music": music,
        "label": m.label,
        "painting": {
            "source_width": m.source_width,
            "source_height": m.source_height,
            "source_aspect": round(source_aspect, 6),
            "box": [m.box_x, m.box_y, m.box_w, m.box_h],
            "box_aspect": round(box_aspect, 6),
            "aspect_error": round(err, 6),
            "aspect_error_limit": MAX_ASPECT_ERROR,
            "painting_frames": m.painting_frames,
            "note": (
                "Every frame before the end card uses this same painting rectangle. "
                "The frame is padded with paper. The painting is not stretched."
            ),
        },
        "layers": m.layers,
        "captions": [
            {
                "index": c.index,
                "text": c.text,
                "t0_s": round(c.t0, 4),
                "t1_s": round(c.t1, 4),
                "fade_s": c.fade_s,
                "fully_visible_frames": c.fully_visible_frames,
                "full_visible_s": round(c.full_visible_s, 4),
                "full_visible_limit_s": MIN_FULL_VISIBLE_S,
                "ok": c.full_visible_s + 1e-9 >= MIN_FULL_VISIBLE_S,
            }
            for c in m.captions
        ],
        "caption_rule": {
            "min_full_visible_s": MIN_FULL_VISIBLE_S,
            "measured_min_full_visible_s": round(min(full_times), 4) if full_times else None,
            "fade_excluded": True,
            "note": (
                "full_visible_s is counted from frames the renderer drew at full opacity. "
                "Fade in and fade out (0.5 s each) are not included."
            ),
        },
        "end_card": {
            "title": m.end_title,
            "signature": m.end_signature,
            "expected_title": m.expected_title,
            "expected_signature": m.expected_signature,
            "exact": m.end_title == m.expected_title and m.end_signature == m.expected_signature,
        },
        "final_hold": {
            "preencode_max_abs_diff": m.preencode_max_abs,
            "decoded_mae_rgb": [round(v, 4) for v in m.decoded_mae],
            "decoded_mean_delta_rgb": [round(v, 4) for v in m.decoded_mean_delta],
            "decoded_psnr_db": None if m.decoded_psnr == float("inf") else round(m.decoded_psnr, 3),
            "mae_limit": MAX_DECODED_MAE,
            "mean_delta_limit": MAX_ABS_MEAN_DELTA,
            "opening_frame_mae_rgb": [round(v, 4) for v in m.cover_decoded_mae],
            "opening_frame_mean_delta_rgb": [round(v, 4) for v in m.cover_decoded_mean_delta],
            "paper_ring_mean_abs": round(m.ring_mean_abs, 4),
        },
        "end_card_pixels": {
            "decoded_mae_rgb": [round(v, 4) for v in m.end_card_mae],
            "decoded_mean_delta_rgb": [round(v, 4) for v in m.end_card_mean_delta],
        },
    }


def report_text(data: dict) -> str:
    """Build the plain text report."""
    lines = [
        f"Living Canvas check: {data['gate']}",
        f"Video: {data['video']}",
        f"Format: {data['format']} ({data['dimensions']['width']}x{data['dimensions']['height']})",
        (
            f"Expected size: {data['dimensions']['expected_width']}x{data['dimensions']['expected_height']}"
        ),
        f"Duration: {data['duration_s']:.3f} s (expected {data['expected_duration_s']:.1f} s)",
        "",
        data["music"]["note"],
        "",
        f"On-screen label during the build: \"{data['label']}\"",
        "",
        "Painting aspect (same rectangle on every painting frame):",
        (
            f"  source {data['painting']['source_width']}x{data['painting']['source_height']}"
            f"  aspect {data['painting']['source_aspect']:.6f}"
        ),
        (
            f"  on screen {data['painting']['box'][2]}x{data['painting']['box'][3]}"
            f"  aspect {data['painting']['box_aspect']:.6f}"
        ),
        (
            f"  aspect error {data['painting']['aspect_error'] * 100:.4f}%"
            f"  (limit {data['painting']['aspect_error_limit'] * 100:.1f}%)"
        ),
        f"  painting frames checked: {data['painting']['painting_frames']}",
        "",
        "Layers (pixel counts, reveal order):",
    ]
    for name, count in data["layers"].items():
        lines.append(f"  {name}: {count}")
    lines += [
        "",
        "Captions, full visibility, fades not counted:",
        data["caption_rule"]["note"],
    ]
    for cap in data["captions"]:
        flag = "OK" if cap["ok"] else "SHORT"
        lines.append(
            f"  {cap['index']:2d}. {cap['full_visible_s']:.3f} s  {flag}  "
            f"({cap['fully_visible_frames']} frames)  {cap['text']}"
        )
    measured = data["caption_rule"]["measured_min_full_visible_s"]
    lines.append(
        f"  Minimum: {measured:.3f} s (required >= {data['caption_rule']['min_full_visible_s']:.1f} s)"
    )
    end = data["end_card"]
    lines += [
        "",
        "End card:",
        f"  {end['title']}",
        f"  {end['signature']}",
        f"  Exact match: {'yes' if end['exact'] else 'no'}",
        "",
        "Final held painting vs the source after scaling:",
        f"  Before encoding, largest channel difference: {data['final_hold']['preencode_max_abs_diff']}",
        f"  Decoded mean absolute error RGB: {_rgb(data['final_hold']['decoded_mae_rgb'])}",
        f"  Decoded mean colour shift RGB: {_rgb(data['final_hold']['decoded_mean_delta_rgb'])}",
        f"  Decoded PSNR: {data['final_hold']['decoded_psnr_db']} dB",
        f"  Opening frame mean absolute error RGB: {_rgb(data['final_hold']['opening_frame_mae_rgb'])}",
        f"  Paper margin error: {data['final_hold']['paper_ring_mean_abs']}",
        f"  End card mean absolute error RGB: {_rgb(data['end_card_pixels']['decoded_mae_rgb'])}",
    ]
    if data["failures"]:
        lines += ["", "What failed:"]
        lines.extend(f"- {item}" for item in data["failures"])
    else:
        lines += ["", "Every check passed."]
    lines.append("")
    return "\n".join(lines)


def _rgb(values: list[float]) -> str:
    """Format an RGB triple for the report."""
    return " ".join(f"{v:.3f}" for v in values)
