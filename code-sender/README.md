# Code Sender

A spaced, capped Gmail send queue with a dry run mode. It is a Google Apps Script bound to a Google Sheet. It sends only stored Gmail drafts that are listed in the Queue tab, at their slot, and only after every gate passes. A 1-minute trigger checks the queue.

**DRY_RUN is a hard constant at the top of `src/send-queue.gs` and is true.** While it is true the script never sends. It only logs WOULD SEND or WOULD HOLD, with the reason, to the Log tab.

## Files

| file | what it is |
|---|---|
| `src/send-queue.gs` | The queue script, for the account that sends. |
| `src/inbox-mirror.gs` | Optional. Runs in a second inbox and writes a small read-only mirror, so replies there also hold a row. |
| `src/appsscript.*.json` | The Apps Script manifests with the needed scopes. |
| `tests/` | Node tests that run the scripts against a made-up mailbox. |

## The gates

A row sends only if all of these pass, otherwise it is held and never retried:

- the row is armed, its slot is today, and it is at or after the slot but not more than 5 minutes late
- the slot is not on :00, is inside the send window, and is not on a day off
- the row has an approval reference and a readback reference
- PAUSE_ALL is off, and the sheet sync and the second inbox mirror are fresh
- the recipient is not on the do-not-contact tab or the holds tab
- the draft still matches the queue: same From, To, subject and thread, no Cc or Bcc, no attachments, same body
- nobody has replied, and there is no bounce
- the hourly and daily caps allow one more

## Config

Edit the `CFG_DEFAULT` block near the top of `src/send-queue.gs`, or set keys in the Config tab:

- `FROM`: your sending address (example: `studio@example.com`)
- `OWN_DOMAINS`: every domain that counts as you
- `TZ`, `WINDOW_START`, `WINDOW_END`
- `CAPS`: per day and per hour, with neutral defaults of 10 a day and 1 an hour
- `HOLIDAYS`: days off

## Setup note

1. Make a Google Sheet with tabs Queue, Config, Dnc, Holds, Sync, Mirror and Log. The Queue columns are listed in `Q_COLS` in `src/send-queue.gs`.
2. Open Extensions, then Apps Script. Paste `src/send-queue.gs`, and under Project Settings turn on "Show appsscript.json" and paste `src/appsscript.send-queue.json`.
3. Run `tick` once by hand and allow the permissions. This first run only logs.
4. Run `install` once to create the 1-minute trigger. It can only log while DRY_RUN is true.
5. Optional second inbox: in that account, create a standalone Apps Script, paste `src/inbox-mirror.gs` and `src/appsscript.inbox-mirror.json`, set `SHEET_ID`, share the sheet with that account, and run `install`.
6. Fill the Queue tab with draft rows. Read the Log tab for a few days before you think about turning DRY_RUN off.

## Tests

```bash
node tests/test-send-queue.js
```

Needs Node.js 18 or newer.

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
