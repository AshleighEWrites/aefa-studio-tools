"""Funnel counts on the made-up example sheet."""

from datetime import date
from pathlib import Path

import pytest

from funnel_tracker.__main__ import main
from funnel_tracker.funnel import SheetError, count_stages, load_sheet, render_table, variants

SHEET = Path(__file__).resolve().parents[1] / "examples" / "example-sheet.csv"


def counts(rows, **kw):
    return {s.name: s.count for s in count_stages(rows, **kw)}


def test_example_sheet_loads():
    rows = load_sheet(SHEET)
    assert len(rows) == 10
    assert rows[0].contact_id == "example-01"


def test_stage_counts():
    assert counts(load_sheet(SHEET)) == {"sent": 10, "follow-up": 4, "replied": 5, "call booked": 3}


def test_share_of_previous_skips_followup_side_stage():
    stages = {s.name: s.of_previous for s in count_stages(load_sheet(SHEET))}
    assert stages["sent"] is None
    assert stages["replied"] == pytest.approx(0.5)
    assert stages["call booked"] == pytest.approx(0.6)


def test_date_window():
    got = counts(load_sheet(SHEET), start=date(2026, 3, 4), end=date(2026, 3, 5))
    assert got["sent"] == 4


def test_by_variant():
    rows = load_sheet(SHEET)
    assert variants(rows) == ["A", "B"]
    assert counts(rows, variant="A")["replied"] == 3
    assert counts(rows, variant="B")["replied"] == 2


def test_missing_column_is_an_error(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("contact_id,sent_date\nx,2026-03-01\n")
    with pytest.raises(SheetError, match="missing columns"):
        load_sheet(bad)


def test_bad_date_is_an_error(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("contact_id,sent_date,replied,call_booked\nx,March 1,n,n\n")
    with pytest.raises(SheetError, match="YYYY-MM-DD"):
        load_sheet(bad)


def test_table_renders():
    table = render_table(count_stages(load_sheet(SHEET)))
    assert "| sent | 10 |  |" in table


def test_cli(capsys):
    assert main([str(SHEET), "--by-variant"]) == 0
    out = capsys.readouterr().out
    assert "variant A" in out and "| call booked | 3 | 60% |" in out
    assert main(["/nonexistent/sheet.csv"]) == 2
