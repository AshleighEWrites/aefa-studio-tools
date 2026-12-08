# Funnel Tracker

Counts emails sent, replies and booked calls from a simple sheet. One CSV row per contact, and the tool prints a small table of each stage with the share that moved on from the stage before.

## The sheet

```text
contact_id,sent_date,followup_date,replied,reply_date,call_booked,variant
```

Dates are YYYY-MM-DD or blank. The yes/no columns take y or n. `variant` is optional and lets you compare two versions of an email.

`examples/example-sheet.csv` is made-up example data.

## Run it

Needs Python 3.11 or newer. No other packages.

```bash
PYTHONPATH=src python -m funnel_tracker examples/example-sheet.csv
PYTHONPATH=src python -m funnel_tracker examples/example-sheet.csv --from 2026-03-04 --to 2026-03-05 --by-variant
```

## Tests

```bash
pytest
```

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
