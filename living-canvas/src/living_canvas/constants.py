"""Timing, sizes, and colours for a Living Canvas.

The paper colours sit around the painting. They are never mixed into a
finished painting pixel. The painting itself is only ever scaled uniformly
and revealed.
"""

from dataclasses import dataclass

FPS = 30
DURATION_S = 49.5
N_FRAMES = int(round(DURATION_S * FPS))  # 1485

COVER_END = 1.5
BLANK_END = 2.5
HOLD_START = 39.5
HOLD_END = 43.5
END_CARD_START = 44.5

CAPTION_START = 2.5
CAPTION_END = 43.3
CAPTION_FADE_S = 0.5
MIN_FULL_VISIBLE_S = 3.0

LABEL = "how the layers build"
SIGNATURE = "Ashleigh Elizabeth | Fine Art"

# Paper and ink. RGB, not a grade on the painting.
SURROUND = (225, 221, 213)
BLANK = (244, 240, 234)
END_BG = (245, 237, 224)
INK = (32, 30, 28)

LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)

# Decoded H.264 (yuv420p, limited range) is not bit-exact. A flat frame shifts
# by about 2 levels. These limits still fail a real tint or a stretch.
# Calibrated for crf 16.
MAX_DECODED_MAE = 6.0
MAX_ABS_MEAN_DELTA = 3.0
MAX_RING_MEAN_ABS = 8.0
MAX_ASPECT_ERROR = 0.01
MAX_DURATION_ERROR_S = 0.15


@dataclass(frozen=True)
class Stage:
    """One named stretch of the timeline, in seconds."""
    name: str
    start: float
    end: float

    @property
    def duration(self) -> float:
        """Length of the stage in seconds."""
        return self.end - self.start


# Reveal order: sky, grounding (bottom band first), darks, each colour,
# glowing light, then whatever is left.
STAGES: tuple[Stage, ...] = (
    Stage("sky", 2.5, 7.0),
    Stage("grounding-lower", 7.0, 10.0),
    Stage("grounding-middle", 10.0, 13.0),
    Stage("grounding-upper", 13.0, 16.0),
    Stage("darks", 16.0, 20.5),
    Stage("reds", 20.5, 22.5),
    Stage("oranges", 22.5, 24.5),
    Stage("yellows", 24.5, 26.5),
    Stage("greens", 26.5, 28.5),
    Stage("blues", 28.5, 30.5),
    Stage("light", 30.5, 35.0),
    Stage("finish", 35.0, 39.5),
)

STAGE_INDEX = {stage.name: i for i, stage in enumerate(STAGES)}
