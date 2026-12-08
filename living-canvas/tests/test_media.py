"""ffmpeg is invoked as an argument list. A short file round-trips."""

from pathlib import Path

import numpy as np
from PIL import Image

from living_canvas.media import build_ffmpeg_cmd, encode_stream, extract_frames, probe_video


def test_command_is_a_list_and_not_a_shell_string(tmp_path):
    music = tmp_path / "song.wav"
    dest = tmp_path / "out.mp4"
    cmd = build_ffmpeg_cmd(1920, 1080, 30, 49.5, dest, music)
    assert isinstance(cmd, list)
    assert all(isinstance(part, str) for part in cmd)
    assert str(music) in cmd
    assert "shell" not in cmd
    joined = " ".join(cmd)
    assert "&&" not in joined
    assert "; " not in joined


def test_silent_roundtrip_and_exact_frame_numbers(tmp_path):
    frames = [np.full((64, 96, 3), value, np.uint8) for value in (0, 40, 80, 120, 160, 200, 240, 20, 60, 100)]
    dest = tmp_path / "seq.mp4"
    encode_stream(frames, 96, 64, 30, 10 / 30, dest, None)
    info = probe_video(dest)
    assert (info["width"], info["height"]) == (96, 64)
    assert info["has_audio"] is True
    grabbed = extract_frames(dest, [0, 4, 9], tmp_path / "grabs")
    means = [float(np.asarray(Image.open(path).convert("RGB")).mean()) for path in grabbed]
    assert means[0] < 12
    assert 140 < means[1] < 180
    assert 80 < means[2] < 120
    assert not Path(str(dest) + ".log").exists()
