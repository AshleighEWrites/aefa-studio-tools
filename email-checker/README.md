# Email Checker

A quality check for outgoing studio email against your own style rules. It reads saved emails as JSON and prints PASS or FAIL for each one, with a reason for every failed rule. It sends nothing and edits nothing.

## Rules it checks

All rules live in a JSON config file, so you set your own:

- words you never want in an email (`banned_words`)
- no dashes and no stray markdown
- the From address is your sender
- the first line matches your greeting, and the last typed line is your sign-off
- before a reply: no clock times, no prices, no attachments, no cc, and a word limit
- the recipient is not on your do-not-contact list
- no address appears twice in one batch

Tone and judgment stay with a person.

## Run it

Needs Python 3.11 or newer. No other packages.

```bash
PYTHONPATH=src python -m emailcheck --config examples/config.example.json examples/email.example.json
```

Or install it with `pip install -e .` and use `python -m emailcheck`.

## Tests

```bash
pytest
```

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
