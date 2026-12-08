"""Funnel counts from one CSV sheet.

The sheet has one row per contact and these columns:

    contact_id, sent_date, followup_date, replied, reply_date, call_booked, variant

Dates are YYYY-MM-DD or blank. The yes/no columns accept y or n. `variant` is an
optional label for comparing two versions of an email.

Stages, each counted once per contact:

    sent           a sent_date is filled in
    follow-up      a followup_date is filled in
    replied        replied is y
    call booked    call_booked is y
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REQUIRED_COLUMNS = ("contact_id", "sent_date", "replied", "call_booked")


@dataclass(frozen=True)
class Row:
    """One contact's row in the sheet."""

    contact_id: str
    sent_date: date | None
    followup_date: date | None
    replied: bool
    reply_date: date | None
    call_booked: bool
    variant: str = ""


@dataclass(frozen=True)
class Stage:
    """One funnel stage: how many contacts reached it, and the share of the stage before."""

    name: str
    count: int
    of_previous: float | None


class SheetError(ValueError):
    """The sheet is missing a column or has a value that cannot be read."""


def parse_date(value: str, where: str) -> date | None:
    """Parse YYYY-MM-DD, or None for a blank cell."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise SheetError(f"{where}: {value!r} is not a YYYY-MM-DD date") from exc


def parse_yes(value: str) -> bool:
    """y, yes or true (any case) means yes."""
    return (value or "").strip().lower() in {"y", "yes", "true"}


def load_sheet(path: Path) -> list[Row]:
    """Read the CSV sheet. Raises SheetError for missing columns or bad dates."""
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise SheetError(f"missing columns: {', '.join(missing)}")
        rows = []
        for number, raw in enumerate(reader, start=2):
            where = f"row {number}"
            rows.append(
                Row(
                    contact_id=(raw.get("contact_id") or "").strip(),
                    sent_date=parse_date(raw.get("sent_date", ""), f"{where} sent_date"),
                    followup_date=parse_date(raw.get("followup_date", ""), f"{where} followup_date"),
                    replied=parse_yes(raw.get("replied", "")),
                    reply_date=parse_date(raw.get("reply_date", ""), f"{where} reply_date"),
                    call_booked=parse_yes(raw.get("call_booked", "")),
                    variant=(raw.get("variant") or "").strip(),
                )
            )
    return rows


def _in_window(day: date | None, start: date | None, end: date | None) -> bool:
    """True when the date exists and falls inside the window."""
    if day is None:
        return False
    return (start is None or day >= start) and (end is None or day <= end)


def count_stages(rows: list[Row], start: date | None = None, end: date | None = None,
                 variant: str | None = None) -> list[Stage]:
    """Count each stage, optionally inside a date window and for one variant.

    Sent and follow-ups are dated by their own date, replies by reply_date (or
    sent_date when reply_date is blank), and booked calls by sent_date.
    """
    if variant is not None:
        rows = [r for r in rows if r.variant == variant]
    sent = [r for r in rows if _in_window(r.sent_date, start, end)]
    followups = [r for r in rows if _in_window(r.followup_date, start, end)]
    replies = [r for r in rows if r.replied and _in_window(r.reply_date or r.sent_date, start, end)]
    booked = [r for r in sent if r.call_booked]
    chain = [("sent", len(sent)), ("follow-up", len(followups)), ("replied", len(replies)),
             ("call booked", len(booked))]
    stages = []
    previous: int | None = None
    for name, count in chain:
        share = None if previous in (None, 0) else count / previous
        stages.append(Stage(name, count, share))
        previous = count if name != "follow-up" else previous
    return stages


def render_table(stages: list[Stage]) -> str:
    """A small markdown table of the stages."""
    lines = ["| stage | count | share of stage before |", "|---|---|---|"]
    for s in stages:
        share = "" if s.of_previous is None else f"{s.of_previous * 100:.0f}%"
        lines.append(f"| {s.name} | {s.count} | {share} |")
    return "\n".join(lines)


def variants(rows: list[Row]) -> list[str]:
    """The variant labels in the sheet, in first seen order."""
    seen: list[str] = []
    for r in rows:
        if r.variant and r.variant not in seen:
            seen.append(r.variant)
    return seen
