"""The painting is padded to fit. It is not stretched."""

from living_canvas.constants import LANDSCAPE, PORTRAIT
from living_canvas.layout import layout_for

# Size of the demo photograph. The file itself is not stored in the repo.
DEMO = (2037, 1185)


def test_frame_sizes():
    land = layout_for("landscape", *DEMO)
    port = layout_for("portrait", *DEMO)
    assert (land.frame_w, land.frame_h) == LANDSCAPE
    assert (port.frame_w, port.frame_h) == PORTRAIT


def test_demo_aspect_is_within_one_percent():
    for fmt in ("landscape", "portrait"):
        box = layout_for(fmt, *DEMO)
        assert box.aspect_error(*DEMO) <= 0.01
        assert box.px >= 8 and box.py >= 8
        assert box.caption_top >= box.py + box.ph + 8
        assert box.label_center_y + 24 <= box.py


def test_square_and_wide_sources_are_not_stretched():
    for size in ((1000, 1000), (4000, 800), (800, 2000), (2037, 1185)):
        for fmt in ("landscape", "portrait"):
            box = layout_for(fmt, *size)
            assert box.aspect_error(*size) <= 0.01
            assert box.pw <= box.frame_w - 16
            assert box.ph <= box.frame_h - 16
