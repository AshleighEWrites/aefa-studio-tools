# Funnel Tracker

Counts emails sent, replies and booked calls from a simple sheet. One CSV row per contact. It prints a small table of each stage and the share that moved on from the stage before.

## The problem

Numbers kept in your head, or worked out by hand each week, drift. This tool reads one sheet and counts the same way every time, for any date range, and can compare two versions of an email side by side.

## The sheet

```text
contact_id,sent_date,followup_date,replied,reply_date,call_booked,variant
```

Dates are YYYY-MM-DD or blank. The yes or no columns take y or n. `variant` is optional. A bad date or a missing column stops the run with a clear message.

## Quick start

Needs Python 3.11 or newer. No other packages.

```bash
PYTHONPATH=src python3 -m funnel_tracker examples/example-sheet.csv
PYTHONPATH=src python3 -m funnel_tracker examples/example-sheet.csv \
  --from 2026-03-04 --to 2026-03-05 --by-variant
```

Or run `pip install -e .` once and drop the `PYTHONPATH`.

## Example run on fake data

`examples/example-sheet.csv` is made-up data: ten rows named example-01 to example-10.

```text
| stage | count | share of stage before |
|---|---|---|
| sent | 10 |  |
| follow-up | 4 | 40% |
| replied | 5 | 50% |
| call booked | 3 | 60% |
```

With `--by-variant` you also get one table for each variant, so you can see which version did better.

## How it is tested

```bash
pytest
```

9 tests on the example sheet: the stage counts, the shares, a date window, variants, a missing column, a bad date, the table text and the command line exit codes.

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
