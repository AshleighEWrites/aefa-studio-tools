# Studio Tools

A small toolkit that Ashleigh Elizabeth's Grok Bot team built and runs while she paints. Four tools, each in its own folder:

| folder | what it does |
|---|---|
| [living-canvas](living-canvas/) | Turns a painting photo into a slow light reveal video, in 16:9 and 9:16, with an automatic quality check. |
| [email-checker](email-checker/) | A quality check for outgoing studio email against your own style rules. |
| [code-sender](code-sender/) | A spaced, capped Gmail send queue with a dry run mode. |
| [funnel-tracker](funnel-tracker/) | Counts emails sent, replies and booked calls from a simple sheet. |

## Layout

Each tool keeps its code in `src/`, its tests in `tests/` and its sample files in `examples/`.

## Run all the tests

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash run_tests.sh
```

Or, if you use make: `make test`. You need Python 3.11 or newer, Node.js 18 or newer and ffmpeg. The same tests run on every push in GitHub Actions.

## Privacy

This repo holds code, tests and made-up example data only. There are no real contacts, email addresses, sheets or paintings in it.

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
