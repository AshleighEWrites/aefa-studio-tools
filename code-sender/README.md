# Code Sender

A spaced, capped Gmail send queue with a dry run mode. It is a Google Apps Script bound to a Google Sheet. It sends only stored Gmail drafts that are listed in the Queue tab, at their slot, and only after every safety check passes. A 1-minute trigger looks at the queue.

**DRY_RUN is a hard constant at the top of `src/send-queue.gs`, and it is true.** While it is true the script never sends. It only writes WOULD SEND or WOULD HOLD, with the reason, to the Log tab.

## The problem

Sending a list of emails by hand is slow and easy to get wrong. Sending them all at once is worse. This script puts each email on a slot, keeps the pace under an hourly and a daily cap, and holds anything that looks off instead of guessing. A hold is logged once and never retried.

## Files

| file | what it is |
|---|---|
| `src/send-queue.gs` | The queue script, for the account that sends. |
| `src/inbox-mirror.gs` | Optional. Runs in a second inbox and writes a small read-only mirror, so a reply there also holds a row. |
| `src/appsscript.*.json` | The Apps Script manifests with the permissions needed. |
| `tests/` | Node tests that run the scripts against a made-up mailbox. |

## The checks

A row sends only if all of these pass:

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

## Quick start

1. Make a Google Sheet with tabs Queue, Config, Dnc, Holds, Sync, Mirror and Log. The Queue columns are listed in `Q_COLS` in `src/send-queue.gs`.
2. Open Extensions, then Apps Script. Paste `src/send-queue.gs`. In Project Settings turn on "Show appsscript.json" and paste `src/appsscript.send-queue.json`.
3. Run `tick` once by hand and allow the permissions. This first run only logs.
4. Run `install` once to create the 1-minute trigger. It can only log while DRY_RUN is true.
5. Optional second inbox: in that account make a standalone Apps Script, paste `src/inbox-mirror.gs` and `src/appsscript.inbox-mirror.json`, set `SHEET_ID`, share the sheet with that account, and run `install`.
6. Fill the Queue tab with draft rows. Read the Log tab for a few days before you think about turning DRY_RUN off.

## Example run on fake data

The tests build five made-up drafts and one fake mailbox. This is the Log for three of them, from a real run of that harness. Row q2 is on the do-not-contact list, and the second inbox mirror had gone stale before q3:

```text
queue_id | slot_pt          | decision    | reason
q1       | 2026-03-10 09:11 | WOULD SEND  | all gates pass (hour 1/1, day 5/10, 0 min after slot)
q2       | 2026-03-10 10:11 | WOULD HOLD  | do-not-contact
q3       | 2026-03-10 11:11 | WOULD HOLD  | second inbox mirror stale (121 min; max 15)
send() calls: 0
```

## How it is tested

```bash
node tests/test-send-queue.js
```

Needs Node.js 18 or newer. The 20 tests run the real script in a sandbox with a mocked Gmail and a mocked sheet. They check that DRY_RUN is true in the source, that a due row would send but nothing is sent, and that each check holds a row for the right reason: late, paused, stale sync, stale mirror, do-not-contact, holds list, reply seen, missing approval, changed body, slot on :00, outside the window, holiday and the hourly cap. They also check that a hold is logged once, that a live sandbox sends exactly once and never twice, and that `install` creates one trigger.

## Copyright

Copyright (c) 2026 Ashleigh Elizabeth. All rights reserved. Shared for viewing only.
