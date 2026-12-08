# Living Canvas

A painting photo goes in. A slow light reveal video comes out, in two shapes: landscape (16:9, 1920x1080) and vertical (9:16, 1080x1920). The finished painting seems to build itself on a blank canvas, layer by layer, using only the pixels of the real photo. Every run ends with an automatic quality check.

## The problem

A reveal video is easy to get slightly wrong. The painting gets stretched to fit the frame, a caption flashes by too fast to read, or the colours shift in the encoder. Checking that by eye, for two shapes, every time, is slow. This tool measures the finished files and fails the run when a number is off.

## What it does and does not do

- It reveals the painting left to right, in layers worked out from the colours and brightness already in the photo: sky, grounding, darks, each colour, light, then the rest.
- It never tints, warps or stretches the painting. If the photo does not fit the frame, the extra space is plain paper coloured padding.
- It shows captions you give it, each fully on screen for at least 3 seconds, then ends on a title card.
- It runs fully offline. It makes no network calls and uses no generative image or video service.

## Quick start

You need Linux, Python 3.11 or newer and ffmpeg (`sudo apt-get install ffmpeg` if `ffmpeg -version` fails).

```bash
pip install -r requirements.txt
pip install -e .
living-canvas render \
  --image my-painting.jpg \
  --title "My Painting" \
  --captions examples/sample-captions.md \
  --set 1 \
  --out out
```

To type the captions yourself, repeat `--line "..."` instead of `--captions`. Add `--music song.mp3` for sound (silent otherwise). Add `--formats landscape` or `--formats portrait` for one shape only. Keep your photos and outputs outside this folder.

## Example run on fake data

Make a small made-up picture, then render it:

```bash
python3 - <<'PY'
from PIL import Image, ImageDraw
im = Image.new("RGB", (800, 600), (120, 170, 230))
d = ImageDraw.Draw(im)
d.rectangle([0, 400, 800, 600], fill=(90, 120, 70))
d.ellipse([550, 60, 700, 210], fill=(250, 220, 120))
d.rectangle([100, 300, 260, 420], fill=(160, 60, 50))
im.save("example.png")
PY
living-canvas render --image example.png --title "Test" \
  --captions examples/sample-captions.md --set 1 --out out
```

That writes both videos, a cover image, and a JSON report and a text report for each video. This is part of the text report from that run:

```text
Living Canvas check: PASS
Format: 16:9 (1920x1080)
Duration: 49.500 s (expected 49.5 s)

Painting aspect (same rectangle on every painting frame):
  source 800x600  aspect 1.333333
  on screen 1104x828  aspect 1.333333
  aspect error 0.0000%  (limit 1.0%)

Captions, full visibility, fades not counted:
   1. 9.233 s  OK  Every morning starts with the window.
   2. 9.233 s  OK  The light comes in slowly.
  Minimum: 9.233 s (required >= 3.0 s)

End card:
  Exact match: yes

Every check passed.
```

## What the check measures

- Each caption stays fully on screen for at least 3.0 seconds, counted from the frames that were drawn.
- The painting keeps its aspect ratio on every frame, within 1%.
- The video size is exactly 1920x1080 or 1080x1920, and the length is 49.5 seconds.
- The end card shows the title you passed, exactly, then the studio line.
- The held painting matches the source pixels before encoding. After encoding only a small codec difference is allowed, and a tint fails.

Exit codes: 0 all checks passed, 2 bad input, 3 ffmpeg could not write the video, 4 a video was written but a check failed.

## How it is tested

```bash
pytest
```

38 tests cover caption parsing, timing, layout, layer splitting, the check itself and input validation. They build their own tiny test images in code, so no painting is needed. One test reads every source file to confirm the package imports no network or generative libraries and never calls a shell or `eval`.

## Notes

The bundled typeface is EB Garamond under the SIL Open Font License (`src/living_canvas/fonts/OFL.txt`).

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
