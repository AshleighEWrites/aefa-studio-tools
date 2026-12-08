# Living Canvas

A painting photo goes in, and a slow light reveal video comes out: one landscape (16:9, 1920x1080) and one vertical (9:16, 1080x1920). The finished painting seems to build itself on a blank canvas, layer by layer, from the real photo only. It was built by Ashleigh Elizabeth's Grok Bot team while she paints.

Nothing is invented. The tool does not tint, warp or stretch the painting. If the photo does not fill the frame, the extra space is paper coloured padding. Every render ends with an automatic quality check.

## What you need

- Linux with Python 3.11 or newer
- ffmpeg (`sudo apt-get install ffmpeg` if `ffmpeg -version` fails)

## Run it

From this folder:

```bash
pip install -r requirements.txt
pip install -e .
living-canvas render \
  --image ../my-paintings/photo.jpg \
  --title "My Painting" \
  --captions examples/sample-captions.md \
  --set 1 \
  --out ../living-canvas-out
```

That writes both videos, a cover image, and a JSON report plus a plain text report for each video. The first line of the text report says `Living Canvas check: PASS` or `FAIL`.

Leave off `--captions` and repeat `--line "..."` to type captions directly. Leave off music and the videos are silent.

To render only one shape, add `--formats landscape` or `--formats portrait`.

## What the check measures

- Each caption stays fully on screen for at least 3.0 seconds.
- The painting keeps its aspect ratio on every frame, within 1%.
- The video size is 1920x1080 or 1080x1920.
- The end card shows the title you passed, then `Ashleigh Elizabeth | Fine Art`.
- The finished painting matches the source pixels. A tint fails the check.

Exit codes: 0 all checks passed, 2 bad input, 3 ffmpeg could not write, 4 a video was written but a check failed.

## Tests

```bash
pytest
```

The tests draw their own small synthetic images, so no painting is needed.

## Offline and private

The tool runs fully offline. It makes no network calls and uses no generative service. Keep your painting photos and videos outside this folder. The bundled typeface is EB Garamond under the SIL Open Font License (`src/living_canvas/fonts/OFL.txt`).

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
