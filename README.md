# Studio Tools

[![tests](https://github.com/AshleighEWrites/aefa-studio-tools/actions/workflows/tests.yml/badge.svg)](https://github.com/AshleighEWrites/aefa-studio-tools/actions/workflows/tests.yml)

Four small tools for running a painter's studio. I'm Ashleigh, a painter and not a programmer. My Grok Bot team writes this code with me while I paint, and every tool has tests that run on each push.

| tool | the problem it solves |
|---|---|
| [living-canvas](living-canvas/) | A painting photo needs to become a short reveal video, in two shapes, without anyone checking frames by hand. |
| [email-checker](email-checker/) | Every outgoing email should follow the same style rules, and a person should not have to re-read for the same mistakes. |
| [code-sender](code-sender/) | Emails should go out at an even pace, under a daily cap, and only after a list of safety checks pass. |
| [funnel-tracker](funnel-tracker/) | A simple sheet should turn into counts: sent, replies and booked calls. |

## How the pieces fit

The tools do not depend on each other. Each one takes plain files in and gives plain text or files out.

```mermaid
flowchart LR
  photo["Painting photo"] --> LC["living-canvas"]
  LC --> videos["16:9 and 9:16 videos"]
  LC --> qc["Quality report"]

  mail["Email as JSON"] --> EC["email-checker"]
  rules["Style rules JSON"] --> EC
  EC --> verdict["PASS or FAIL with reasons"]

  drafts["Gmail drafts"] --> CS["code-sender"]
  queue["Queue sheet"] --> CS
  CS --> log["Log tab: WOULD SEND or WOULD HOLD"]

  sheet["CSV sheet"] --> FT["funnel-tracker"]
  FT --> table["Stage table"]

  tests["run_tests.sh"] --> CI["GitHub Actions"]
```

## Run all the tests

You need Python 3.11 or newer, Node.js 18 or newer and ffmpeg.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash run_tests.sh
```

Or run `make test`. The same command runs in GitHub Actions on every push. At the time of writing that is 84 tests: 38 for living-canvas, 17 for email-checker, 9 for funnel-tracker and 20 for code-sender.

## How it is built

- One job per tool, and a `src/`, `tests/` and `examples/` folder in each.
- Anything that sends mail has a dry run mode that is on by default.
- Tests use made-up data only. There are no real contacts, addresses or paintings in this repo.
- Behavior that is the same every time lives in code. A person keeps the judgment calls.

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only. See [CONTRIBUTING.md](CONTRIBUTING.md).
