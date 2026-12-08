"""Command line: python -m funnel_tracker SHEET.csv [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--by-variant]"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from funnel_tracker.funnel import SheetError, count_stages, load_sheet, render_table, variants


def main(argv: list[str] | None = None) -> int:
    """Print the funnel table. Exit 0 on success, 2 when the sheet cannot be read."""
    parser = argparse.ArgumentParser(prog="funnel_tracker", description=__doc__)
    parser.add_argument("sheet", type=Path)
    parser.add_argument("--from", dest="start", type=date.fromisoformat)
    parser.add_argument("--to", dest="end", type=date.fromisoformat)
    parser.add_argument("--by-variant", action="store_true", help="also print one table per variant")
    args = parser.parse_args(argv)
    try:
        rows = load_sheet(args.sheet)
    except (SheetError, OSError) as exc:
        print(f"cannot read sheet: {exc}", file=sys.stderr)
        return 2
    print(render_table(count_stages(rows, args.start, args.end)))
    if args.by_variant:
        for v in variants(rows):
            print(f"\nvariant {v}")
            print(render_table(count_stages(rows, args.start, args.end, variant=v)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
