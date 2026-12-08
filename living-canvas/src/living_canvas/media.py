"""ffmpeg and ffprobe. Commands are argument lists. The shell is never involved."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

from living_canvas.errors import RenderError
from living_canvas.validate import require_tool


def build_ffmpeg_cmd(
    width: int,
    height: int,
    fps: int,
    duration: float,
    dest: Path,
    music: Path | None,
) -> list[str]:
    """Build the ffmpeg argument list for one video."""
    ffmpeg = require_tool("ffmpeg")
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
    ]
    if music is not None:
        cmd += [
            "-i",
            str(music),
            "-filter_complex",
            (
                f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"apad=whole_dur={duration:.3f},atrim=0:{duration:.3f},asetpts=N/SR/TB[a]"
            ),
            "-map",
            "0:v",
            "-map",
            "[a]",
        ]
    else:
        cmd += [
            "-f",
            "lavfi",
            "-t",
            f"{duration:.3f}",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-map",
            "0:v",
            "-map",
            "1:a",
        ]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-profile:v",
        "high",
        "-g",
        "60",
        "-keyint_min",
        "30",
        "-fps_mode",
        "cfr",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(dest),
    ]
    return cmd


def encode_stream(frames, width: int, height: int, fps: int, duration: float, dest: Path, music: Path | None) -> None:
    """Pipe frames to ffmpeg and write the video."""
    cmd = build_ffmpeg_cmd(width, height, fps, duration, dest, music)
    log_path = dest.with_suffix(dest.suffix + ".log")
    with log_path.open("w", encoding="utf-8") as err_file:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=err_file,
        )
        assert proc.stdin is not None
        try:
            for frame in frames:
                if (
                    frame.shape != (height, width, 3)
                    or frame.dtype != np.uint8
                    or not frame.flags["C_CONTIGUOUS"]
                ):
                    frame = np.ascontiguousarray(frame)
                    if frame.shape != (height, width, 3) or frame.dtype != np.uint8:
                        raise RenderError("The renderer produced a frame of the wrong size.")
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
            code = proc.wait(timeout=900)
        except BrokenPipeError:
            proc.wait(timeout=30)
            code = proc.returncode if proc.returncode is not None else 1
        except Exception:
            proc.kill()
            proc.wait(timeout=30)
            raise
    err_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    if code != 0 or not dest.is_file() or dest.stat().st_size < 1000:
        raise RenderError(_ffmpeg_message(err_text))
    log_path.unlink(missing_ok=True)


def probe_video(path: Path) -> dict:
    """Read video details with ffprobe."""
    ffprobe = require_tool("ffprobe")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_streams",
        "-show_format",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        detail = (result.stderr or "").strip()
        raise RenderError(f"Could not read the rendered video. {detail}".strip())
    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RenderError("Could not read the rendered video.") from exc
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise RenderError("The rendered file has no video stream.")
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    return {
        "width": int(video["width"]),
        "height": int(video["height"]),
        "duration": duration,
        "has_audio": any(s.get("codec_type") == "audio" for s in data.get("streams", [])),
    }


def extract_frames(video: Path, frame_indices: list[int], dest_dir: Path) -> list[Path]:
    """Pull exact frame numbers (0-based) out of a video, in that order."""
    if not frame_indices:
        return []
    dest_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = require_tool("ffmpeg")
    order = sorted(range(len(frame_indices)), key=lambda i: frame_indices[i])
    sorted_idx = [frame_indices[i] for i in order]
    expr = "+".join(f"eq(n,{i})" for i in sorted_idx)
    pattern = dest_dir / "grab_%02d.png"
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video),
        "-vf",
        f"select='{expr}'",
        "-fps_mode",
        "vfr",
        str(pattern),
    ]
    result = subprocess.run(cmd, capture_output=True, check=False)
    if result.returncode != 0:
        detail = (result.stderr or b"").decode("utf-8", "replace").strip()
        raise RenderError(f"Could not read frames back from the video. {detail}".strip())
    grabbed = sorted(dest_dir.glob("grab_*.png"))
    if len(grabbed) != len(frame_indices):
        raise RenderError(
            f"Expected {len(frame_indices)} check-frames from the video, got {len(grabbed)}."
        )
    # ffmpeg numbers the selected frames in ascending frame-index order.
    placed = [Path()] * len(frame_indices)
    for out_i, src_i in enumerate(order):
        placed[src_i] = grabbed[out_i]
    return placed


def _ffmpeg_message(err: bytes | str) -> str:
    """Turn an ffmpeg error into a readable message."""
    if isinstance(err, bytes):
        text = err.decode("utf-8", "replace").strip()
    else:
        text = (err or "").strip()
    if not text:
        text = "ffmpeg did not write the video."
    # Keep the operator's screen short.
    lines = [line for line in text.splitlines() if line.strip()]
    return "ffmpeg failed: " + " ".join(lines[-4:])
