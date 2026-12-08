# Email Checker

A quality check for outgoing studio email against your own style rules. It reads emails saved as JSON, prints PASS or FAIL for each one, and gives a reason for every rule that failed. It sends nothing and edits nothing.

## The problem

When the same few mistakes keep showing up in drafts, such as a dash, a stray bit of markdown, the wrong sign-off or a clock time too early, a person ends up re-reading every email for the same list. This tool checks that list the same way every time and leaves tone and judgment to a person.

## Rules

All rules come from one JSON config file, so the code carries no one's personal style. See `examples/config.example.json`.

- words you never want in an email (`banned_words`)
- no dashes and no stray markdown
- the From address is your sender
- the first line matches your greeting pattern, and the last typed line is your sign-off
- before a reply: no clock times, no attachments, no cc or bcc, and a word limit
- the recipient is not on your do-not-contact list
- no address appears twice in one batch

Text below a `-- ` signature line is not checked, and words inside links are ignored.

## Quick start

Needs Python 3.11 or newer. No other packages.

```bash
PYTHONPATH=src python3 -m emailcheck \
  --config examples/config.example.json \
  examples/email.example.json
```

Or run `pip install -e .` once and drop the `PYTHONPATH`. Exit code 0 means every email passed, 1 means at least one failed.

## Example run on fake data

A clean email (`examples/email.example.json`):

```text
PASS  example-1
== 1 PASS, 0 FAIL of 1
```

The same email with a dash added and the sign-off changed to "Cheers,":

```text
FAIL  example-1
      FAIL dash: use a comma or a period
      FAIL sign-off: last typed line must be 'All the best,'
== 0 PASS, 1 FAIL of 1
```

## How it is tested

```bash
pytest
```

17 tests. A clean email passes. Each rule has a test that breaks exactly that one rule and checks that only that rule fires. More tests cover links, replies, text below the signature, duplicates in a batch and the command line exit codes.

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
