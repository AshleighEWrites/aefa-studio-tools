"""Errors a bot operator can read. These are printed without a traceback."""


class LivingCanvasError(Exception):
    """A problem we can explain in one or two sentences."""


class ValidationError(LivingCanvasError):
    """The command's inputs are missing or not the kind of file we can use."""


class RenderError(LivingCanvasError):
    """ffmpeg failed, or the video could not be written."""
