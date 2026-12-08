"""Counts emails sent, replies and booked calls from a simple sheet."""

from funnel_tracker.funnel import Row, Stage, count_stages, load_sheet, render_table

__all__ = ["Row", "Stage", "count_stages", "load_sheet", "render_table"]
__version__ = "1.0.0"
