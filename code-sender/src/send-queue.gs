/**
 * send-queue.gs: a spaced, capped Gmail send queue with a dry run mode.
 *
 * Runs as a Google Apps Script bound to a Google Sheet. It sends ONLY stored Gmail drafts listed in the Queue tab,
 * at their slot, after every gate passes. A 1-minute trigger checks the queue. One row decision per slot.
 *
 * DRY_RUN is a hard constant. While it is true the script never calls send(); it logs WOULD SEND or
 * WOULD HOLD <reason> to the Log tab and writes only the Queue column dry_decision. Flip it only on purpose,
 * once the dry run log matches what you expect.
 *
 * Never: send a draft not in the Queue, edit or delete a draft, retry a hold, send the same row twice.
 * Tabs: Queue, Config, Dnc, Holds, Sync, Mirror, Log.
 */
var DRY_RUN = true;   // HARD. Do not read this from the sheet or a property.

var CFG_DEFAULT = {
  // CONFIG: your sending address and every domain that counts as you.
  FROM: 'studio@example.com',
  OWN_DOMAINS: ['example.com'],
  FREE_DOMAINS: ['gmail.com', 'yahoo.com', 'aol.com', 'hotmail.com', 'outlook.com', 'icloud.com', 'me.com', 'mac.com',
                 'live.com', 'msn.com', 'comcast.net', 'sbcglobal.net', 'att.net', 'verizon.net', 'protonmail.com'],
  TZ: 'America/Los_Angeles',   // CONFIG: your time zone
  WINDOW_START: '08:00',   // CONFIG: earliest slot
  WINDOW_END: '18:00',     // CONFIG: latest slot
  LATE_GRACE_MIN: 5,
  // CONFIG: neutral defaults. Pace the queue with a per day and per hour cap.
  CAPS: [{from: '2000-01-01', to: '2099-12-31', per_day: 10, per_hour: 1}],
  HOLIDAYS: ['2026-12-25', '2027-01-01'],   // CONFIG: days off, no sends
  SYNC_MAX_AGE_HOURS: 24,
  MIRROR_MAX_AGE_MIN: 15
};

var Q_COLS = ['queue_id', 'day', 'slot_pt', 'kind', 'name', 'to', 'subject', 'thread_id', 'draft_id', 'draft_message_id',
  'first_msg_id', 'body_norm_sha256', 'stored_plain_sha256', 'approval_file', 'approval_line', 'approval_words',
  'approval_line_sha256', 'readback_file', 'readback_line', 'readback_line_sha256', 'package_ref',
  'source_folder', 'source_row', 'note', 'queue_status', 'status_note', 'dry_decision'];

/* ---------------------------------------------------------------- pure helpers (tested in Node) */

function addrOf(s) {
  s = String(s || '').toLowerCase().trim();
  var m = s.match(/<([^>]+)>/);
  return (m ? m[1] : s).trim();
}
function addrList(s) {
  return String(s || '').split(',').map(addrOf).filter(function (a) { return a; });
}
function domainOf(a) { return (addrOf(a).split('@')[1] || ''); }
function isHex64(s) { return /^[0-9a-f]{64}$/.test(String(s || '')); }

function normBody(text) {
  var t = String(text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  t = t.split('\n').map(function (l) { return l.replace(/[ \t\u00a0]+$/, ''); }).join('\n');
  return t.replace(/^\n+/, '').replace(/\n+$/, '');
}

/** 'YYYY-MM-DD HH:MM' (PT wall clock) -> minutes since PT midnight + date string */
function parseSlot(s) {
  var m = String(s || '').match(/^(\d{4}-\d{2}-\d{2}) (\d{2}):(\d{2})$/);
  if (!m) return null;
  return {day: m[1], min: Number(m[2]) * 60 + Number(m[3]), hour: Number(m[2]), minute: Number(m[3])};
}
function hhmmToMin(s) { var p = String(s).split(':'); return Number(p[0]) * 60 + Number(p[1]); }

function capsFor(day, cfg) {
  for (var i = 0; i < cfg.CAPS.length; i++) {
    var c = cfg.CAPS[i];
    if (day >= c.from && day <= c.to) return c;
  }
  return {per_day: 0, per_hour: 0};
}

/**
 * Pure decision for one queue row. f = facts gathered at fire time (see gatherFacts_). Returns
 * {decision: 'SEND'|'HOLD'|'WAIT'|'SKIP', reason}. WAIT = slot not reached yet. SKIP = not armed (no log line).
 * Order matters only for the reason shown; every gate must pass for SEND.
 */
function decide(row, f, cfg) {
  cfg = cfg || CFG_DEFAULT;
  var st = String(row.queue_status || '');
  if (st !== 'armed') return {decision: 'SKIP', reason: 'status ' + st};
  var slot = parseSlot(row.slot_pt);
  if (!slot) return hold('bad slot_pt "' + row.slot_pt + '"');
  if (slot.day !== f.today) return {decision: 'SKIP', reason: 'not today'};
  if (f.nowMin < slot.min) return {decision: 'WAIT', reason: 'slot ahead'};
  var late = f.nowMin - slot.min;
  if (late > cfg.LATE_GRACE_MIN) return hold('re-arm pending: ' + late + ' min after slot (max ' + cfg.LATE_GRACE_MIN + ')');
  if (cfg.HOLIDAYS.indexOf(slot.day) >= 0) return hold('day off ' + slot.day);
  if (slot.minute === 0) return hold('slot on :00');
  if (slot.min < hhmmToMin(cfg.WINDOW_START) || slot.min > hhmmToMin(cfg.WINDOW_END)) return hold('slot outside the send window');

  // approval and readback references for this row
  if (!row.approval_file || !row.approval_line || !row.approval_words || !isHex64(row.approval_line_sha256))
    return hold('no logged approval reference (file, line, approval words, line sha)');
  if (!/\byes\b/i.test(row.approval_words)) return hold('approval words carry no yes: "' + row.approval_words + '"');
  if (!row.readback_file || !row.readback_line || !isHex64(row.readback_line_sha256))
    return hold('no readback PASS reference');
  if (!isHex64(row.body_norm_sha256)) return hold('no stored body sha in queue');

  // box-side sync: DNC, holds, stop lines. Stale sync means we cannot see a new stop, so hold.
  if (f.pauseAll) return hold('PAUSE_ALL is set in Config');
  if (!(f.syncAgeHours <= cfg.SYNC_MAX_AGE_HOURS)) return hold('box sync stale (' + fmtAge(f.syncAgeHours) + ' h; max ' + cfg.SYNC_MAX_AGE_HOURS + ')');
  var to = addrOf(row.to);
  if (f.dnc.indexOf(to) >= 0) return hold('do-not-contact');
  for (var i = 0; i < f.holds.length; i++) {
    var h = f.holds[i];
    if ((h.type === 'address' && h.key === to) || (h.type === 'draft' && h.key === row.draft_id) ||
        (h.type === 'name' && h.key === String(row.name || '').toLowerCase().trim()) ||
        (h.type === 'queue_id' && h.key === row.queue_id))
      return hold('on holds list: ' + h.reason);
  }

  // the stored draft
  var d = f.draft;
  if (!d) return f.sentInThreadAfterLoad ? {decision: 'HOLD', reason: 'draft gone and a later Sent message is in the thread; already sent? check, never resend', alreadySent: true} : hold('draft missing');
  if (addrOf(d.from) !== cfg.FROM) return hold('From is ' + addrOf(d.from) + ', not ' + cfg.FROM);
  var tos = addrList(d.to);
  if (tos.length !== 1 || tos[0] !== to) return hold('To is "' + d.to + '", queue says ' + to);
  if (String(d.cc || '').trim() || String(d.bcc || '').trim()) return hold('draft has Cc or Bcc');
  if (d.subject !== row.subject) return hold('subject changed');
  if (/^zzzz/i.test(d.subject)) return hold('subject starts zzzz');
  if (d.threadId !== row.thread_id) return hold('thread changed (draft is in ' + d.threadId + ')');
  if (d.attachments > 0) return hold('draft has attachments');
  if (d.bodySha !== row.body_norm_sha256) return hold('stored draft body sha differs from the queued sha');
  if (f.liveDraftsInThread !== 1) return hold('one-draft rule: ' + f.liveDraftsInThread + ' live drafts in thread');
  if (f.liveDraftsToAddress !== 1) return hold('one-draft rule: ' + f.liveDraftsToAddress + ' live drafts to this address');

  // contact history
  if (f.bounces > 0) return hold('bounce (mailer-daemon) for this address');
  if (f.mainFromThem > 0) return hold('reply from recipient (spam and trash included)');
  if (f.mainFromDomain > 0) return hold('mail from their domain');
  if (!(f.mirrorAgeMin <= cfg.MIRROR_MAX_AGE_MIN)) return hold('second inbox mirror stale (' + fmtAge(f.mirrorAgeMin) + ' min; max ' + cfg.MIRROR_MAX_AGE_MIN + ')');
  if (f.mirrorFromThem > 0) return hold('reply from recipient in the second inbox');
  if (row.kind === 'first') {
    if (f.threadNonDraft !== 0) return hold('first email thread already has ' + f.threadNonDraft + ' message(s)');
    if (f.mainSentTo > 0) return hold('recipient already in Sent');
    if (f.mirrorSentTo > 0) return hold('recipient already in second inbox Sent');
  } else if (row.kind === 'followup') {
    if (!row.first_msg_id) return hold('follow-up has no first email id');
    if (!f.firstSentInThread) return hold('first email not SENT in this thread');
    if (f.threadNonDraft !== 1) return hold('thread changed: ' + f.threadNonDraft + ' non-draft messages (expected only the first email)');
    if (f.mainSentToOther > 0) return hold('thread changed: other Sent to this address');
  } else {
    return hold('kind "' + row.kind + '" is not handled by the queue');
  }

  // pace and cap
  var caps = capsFor(slot.day, cfg);
  if (f.sentMinutes.indexOf(slot.min) >= 0 || f.plannedOtherMinutes.indexOf(slot.min) >= 0) return hold('re-arm pending: shared minute');
  var hourCount = f.sentInHour + f.plannedOtherInHour + 1;
  if (hourCount > caps.per_hour) return hold('re-arm pending: hour would have ' + hourCount + ' (cap ' + caps.per_hour + ')');
  var dayCount = f.sentToday + f.plannedOtherToday + 1;
  if (dayCount > caps.per_day) return hold('re-arm pending: day would have ' + dayCount + ' (cap ' + caps.per_day + ')');
  return {decision: 'SEND', reason: 'all gates pass (hour ' + hourCount + '/' + caps.per_hour + ', day ' + dayCount + '/' + caps.per_day + ', ' + late + ' min after slot)'};

  function hold(r) { return {decision: 'HOLD', reason: r}; }
  function fmtAge(x) { return (x === undefined || x === null || isNaN(x)) ? 'none' : Math.round(x); }
}

/* ---------------------------------------------------------------- Apps Script side */

function ss_() { return SpreadsheetApp.getActiveSpreadsheet(); }
function tab_(name) { var s = ss_().getSheetByName(name); if (!s) throw new Error('missing tab ' + name); return s; }

function readTable_(name) {
  var v = tab_(name).getDataRange().getValues();
  var head = v[0].map(String);
  return v.slice(1).map(function (r, i) {
    var o = {_row: i + 2};
    head.forEach(function (h, j) { o[h] = r[j] === null || r[j] === undefined ? '' : String(r[j]); });
    return o;
  });
}

function loadCfg_() {
  var cfg = JSON.parse(JSON.stringify(CFG_DEFAULT));
  var kv = {};
  readTable_('Config').forEach(function (r) { kv[r.key] = r.value; });
  if (kv.caps_json) cfg.CAPS = JSON.parse(kv.caps_json);
  if (kv.holidays_json) cfg.HOLIDAYS = JSON.parse(kv.holidays_json);
  if (kv.window_start) cfg.WINDOW_START = kv.window_start;
  if (kv.window_end) cfg.WINDOW_END = kv.window_end;
  if (kv.late_grace_min) cfg.LATE_GRACE_MIN = Number(kv.late_grace_min);
  if (kv.sync_max_age_hours) cfg.SYNC_MAX_AGE_HOURS = Number(kv.sync_max_age_hours);
  if (kv.mirror_max_age_min) cfg.MIRROR_MAX_AGE_MIN = Number(kv.mirror_max_age_min);
  cfg.PAUSE_ALL = String(kv.PAUSE_ALL || '').toUpperCase() === 'TRUE';
  // DRY_RUN is never read from the sheet.
  return cfg;
}

function sha256Hex_(s) {
  var b = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, s, Utilities.Charset.UTF_8);
  return b.map(function (x) { var h = ((x + 256) % 256).toString(16); return h.length === 1 ? '0' + h : h; }).join('');
}

function ptParts_(date, tz) {
  var day = Utilities.formatDate(date, tz, 'yyyy-MM-dd');
  var hm = Utilities.formatDate(date, tz, 'HH:mm').split(':');
  return {day: day, min: Number(hm[0]) * 60 + Number(hm[1])};
}
function ptStamp_(date, tz) { return Utilities.formatDate(date, tz, 'EEE MMM d yyyy h:mm a') + ' PT'; }

function countSearch_(q) { return GmailApp.search(q, 0, 50).length; }

/** All sends today, from the Log tab plus Sent that is not a reply. */
function sentToday_(today, cfg, logRows, queueById) {
  var mins = [];
  var seenMsg = {}, loggedThreads = {};
  logRows.forEach(function (l) {
    var counts = l.decision === 'SENT' || (DRY_RUN && l.decision === 'WOULD SEND');
    if (!counts || l.day !== today) return;
    var q = queueById[l.queue_id];
    var s = q && parseSlot(q.slot_pt);
    if (s) mins.push(s.min);
    if (q) loggedThreads[q.thread_id] = true;
    if (l.sent_message_id) seenMsg[l.sent_message_id] = true;
  });
  // Sent today from your sending address that started the thread and not logged above.
  var threads = GmailApp.search('in:sent newer_than:2d from:' + cfg.FROM, 0, 200);
  threads.forEach(function (t) {
    if (loggedThreads[t.getId()]) return;   // already counted from the Log (for example a send made by another process)
    var msgs = t.getMessages();
    var inboundSeen = false;
    msgs.forEach(function (m) {
      if (m.isDraft()) return;
      var from = addrOf(m.getFrom());
      if (from !== cfg.FROM) { inboundSeen = true; return; }
      var p = ptParts_(m.getDate(), cfg.TZ);
      if (p.day !== today || seenMsg[m.getId()] || inboundSeen) return;
      mins.push(p.min);
    });
  });
  return mins;
}

function mirror_tab_() {
  var rows = readTable_('Mirror');
  var hb = rows.filter(function (r) { return r.kind === 'heartbeat'; })[0];
  return {
    at: hb ? Number(hb.value) : 0,
    inbound: rows.filter(function (r) { return r.kind === 'from'; }).map(function (r) { return addrOf(r.value); }),
    sentTo: rows.filter(function (r) { return r.kind === 'sent_to'; }).map(function (r) { return addrOf(r.value); }),
    sentTodayMins: rows.filter(function (r) { return r.kind === 'sent_today_min'; }).map(function (r) { return Number(r.value); })
  };
}

function gatherFacts_(row, ctx, cfg) {
  var to = addrOf(row.to), dom = domainOf(to);
  var f = {today: ctx.today, nowMin: ctx.nowMin, pauseAll: cfg.PAUSE_ALL, syncAgeHours: ctx.syncAgeHours,
           dnc: ctx.dnc, holds: ctx.holds, mirrorAgeMin: ctx.mirrorAgeMin};
  // cheap gates first: no Gmail calls if the row already fails on time or lists
  var pre = decide(row, Object.assign({}, f, {draft: null, sentInThreadAfterLoad: false}), cfg);
  if (pre.decision !== 'HOLD' || pre.reason !== 'draft missing') return {facts: f, early: pre};

  var draft = null;
  try { draft = GmailApp.getDraft(row.draft_id); } catch (e) { draft = null; }
  var thread = null;
  try { thread = GmailApp.getThreadById(row.thread_id); } catch (e) { thread = null; }
  var msgs = thread ? thread.getMessages() : [];
  if (draft) {
    var m = draft.getMessage();
    f.draft = {from: m.getFrom(), to: m.getTo(), cc: m.getCc(), bcc: m.getBcc(), subject: m.getSubject(),
               threadId: m.getThread().getId(), attachments: m.getAttachments().length,
               bodySha: sha256Hex_(normBody(m.getPlainBody()))};
  } else {
    f.draft = null;
    f.sentInThreadAfterLoad = msgs.some(function (x) {
      return !x.isDraft() && addrOf(x.getFrom()) === cfg.FROM && x.getId() !== row.first_msg_id;
    });
  }
  f.liveDraftsInThread = msgs.filter(function (x) { return x.isDraft(); }).length;
  f.liveDraftsToAddress = countSearch_('in:drafts to:' + to);
  var nonDraft = msgs.filter(function (x) { return !x.isDraft(); });
  f.threadNonDraft = nonDraft.length;
  f.firstSentInThread = nonDraft.some(function (x) { return x.getId() === row.first_msg_id && addrOf(x.getFrom()) === cfg.FROM; });
  f.bounces = countSearch_('in:anywhere from:mailer-daemon "' + to + '"');
  f.mainFromThem = countSearch_('in:anywhere from:' + to);
  f.mainFromDomain = (cfg.FREE_DOMAINS.indexOf(dom) < 0 && cfg.OWN_DOMAINS.indexOf(dom) < 0) ? countSearch_('in:anywhere from:' + dom) : 0;
  var sentThreads = GmailApp.search('in:sent to:' + to, 0, 50);
  f.mainSentTo = sentThreads.length;
  f.mainSentToOther = 0;
  sentThreads.forEach(function (t) {
    t.getMessages().forEach(function (x) {
      if (x.isDraft() || addrOf(x.getFrom()) !== cfg.FROM) return;
      if (addrList(x.getTo()).indexOf(to) < 0) return;
      if (x.getId() !== row.first_msg_id) f.mainSentToOther++;
    });
  });
  var customDom = cfg.FREE_DOMAINS.indexOf(dom) < 0 && cfg.OWN_DOMAINS.indexOf(dom) < 0;
  f.mirrorFromThem = ctx.mirror.inbound.filter(function (a) { return a === to || (customDom && domainOf(a) === dom); }).length;
  f.mirrorSentTo = ctx.mirror.sentTo.indexOf(to) >= 0 ? 1 : 0;

  var slot = parseSlot(row.slot_pt);
  var hourStart = slot.hour * 60, hourEnd = hourStart + 59;
  f.sentToday = ctx.sentMins.length;
  f.sentInHour = ctx.sentMins.filter(function (x) { return x >= hourStart && x <= hourEnd; }).length;
  f.sentMinutes = ctx.sentMins;
  var others = ctx.planned.filter(function (q) { return q.queue_id !== row.queue_id; });
  f.plannedOtherToday = others.length;
  f.plannedOtherInHour = others.filter(function (q) { var s = parseSlot(q.slot_pt); return s.min >= hourStart && s.min <= hourEnd; }).length;
  f.plannedOtherMinutes = others.map(function (q) { return parseSlot(q.slot_pt).min; });
  return {facts: f, early: null};
}

function appendLog_(entry) {
  tab_('Log').appendRow([entry.logged_pt, entry.day, entry.queue_id, entry.draft_id, entry.slot_pt, entry.decision,
    entry.reason, entry.sent_message_id || '', DRY_RUN ? 'DRY_RUN' : 'LIVE']);
}

function setCell_(rowObj, col, value) {
  tab_('Queue').getRange(rowObj._row, Q_COLS.indexOf(col) + 1).setValue(value);
  rowObj[col] = value;
}

/** Trigger handler. */
function tick() { runQueue(new Date()); }

function runQueue(now) {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) { console.log('send-queue: another run holds the lock; skipping'); return {skipped: 'lock'}; }
  try {
    var cfg = loadCfg_();
    var p = ptParts_(now, cfg.TZ);
    var queue = readTable_('Queue');
    var byId = {};
    queue.forEach(function (q) { byId[q.queue_id] = q; });
    var logRows = readTable_('Log');
    var decided = {};
    logRows.forEach(function (l) { if (l.day === p.day) decided[l.queue_id] = true; });

    // in-progress recovery: never retry; Sent decides
    queue.forEach(function (q) {
      if (String(q.queue_status).indexOf('in-progress') !== 0) return;
      recoverInProgress_(q, cfg, now);
    });

    var todays = queue.filter(function (q) { var s = parseSlot(q.slot_pt); return s && s.day === p.day; });
    var due = todays.filter(function (q) {
      var s = parseSlot(q.slot_pt);
      return q.queue_status === 'armed' && s.min <= p.min && !(DRY_RUN && q.dry_decision) && !decided[q.queue_id];
    });
    if (!due.length) return {decided: 0};

    var sync = readTable_('Sync').filter(function (r) { return r.key === 'synced_at_ms'; })[0];
    var mirror = mirror_tab_();
    var ctx = {
      today: p.day, nowMin: p.min,
      syncAgeHours: sync ? (now.getTime() - Number(sync.value)) / 3600000 : NaN,
      mirrorAgeMin: mirror.at ? (now.getTime() - mirror.at) / 60000 : NaN,
      dnc: readTable_('Dnc').map(function (r) { return addrOf(r.address); }),
      holds: readTable_('Holds').map(function (r) { return {key: String(r.key).toLowerCase().trim(), type: r.type, reason: r.reason}; }),
      mirror: mirror
    };
    var results = [];
    due.forEach(function (row) {
      ctx.sentMins = sentToday_(p.day, cfg, readTable_('Log'), byId).concat(mirror.sentTodayMins);
      ctx.planned = todays.filter(function (q) {
        return q.queue_status === 'armed' && !(DRY_RUN && q.dry_decision) && !decided[q.queue_id];
      });
      var g = gatherFacts_(row, ctx, cfg);
      var d = g.early || decide(row, g.facts, cfg);
      if (d.decision === 'WAIT' || d.decision === 'SKIP') return;
      var entry = {logged_pt: ptStamp_(now, cfg.TZ), day: p.day, queue_id: row.queue_id, draft_id: row.draft_id,
                   slot_pt: row.slot_pt, decision: '', reason: d.reason};
      decided[row.queue_id] = true;
      if (d.decision === 'HOLD') {
        entry.decision = DRY_RUN ? 'WOULD HOLD' : 'HELD';
        appendLog_(entry);
        if (DRY_RUN) setCell_(row, 'dry_decision', 'WOULD HOLD ' + d.reason);
        else { setCell_(row, 'queue_status', 'held'); setCell_(row, 'status_note', d.reason); }
      } else if (d.decision === 'SEND') {
        if (DRY_RUN) {
          entry.decision = 'WOULD SEND';
          appendLog_(entry);
          setCell_(row, 'dry_decision', 'WOULD SEND');
        } else {
          sendRow_(row, cfg, now, entry);
        }
      }
      results.push(entry);
    });
    return {decided: results.length, results: results};
  } finally {
    lock.releaseLock();
  }
}

/** LIVE path only. Never reached while DRY_RUN is true. */
function sendRow_(row, cfg, now, entry) {
  if (DRY_RUN) throw new Error('sendRow_ called in DRY_RUN');
  setCell_(row, 'queue_status', 'in-progress ' + now.getTime());
  SpreadsheetApp.flush();
  // last look: if the thread already holds a later Sent from us, do not send again
  var t = GmailApp.getThreadById(row.thread_id);
  var already = t.getMessages().filter(function (x) {
    return !x.isDraft() && addrOf(x.getFrom()) === cfg.FROM && x.getId() !== row.first_msg_id;
  });
  if (already.length) {
    setCell_(row, 'queue_status', 'sent');
    setCell_(row, 'status_note', 'found already sent ' + already[0].getId() + '; not resent');
    entry.decision = 'SENT'; entry.reason = 'already sent before this run; not resent'; entry.sent_message_id = already[0].getId();
    appendLog_(entry);
    return;
  }
  var msg = GmailApp.getDraft(row.draft_id).send();
  var id = msg.getId();
  setCell_(row, 'queue_status', 'sent');
  setCell_(row, 'status_note', 'sent ' + ptStamp_(now, cfg.TZ) + ' ' + id);
  entry.decision = 'SENT'; entry.sent_message_id = id;
  appendLog_(entry);
}

function recoverInProgress_(q, cfg, now) {
  var since = Number(String(q.queue_status).split(' ')[1] || 0);
  var t = null;
  try { t = GmailApp.getThreadById(q.thread_id); } catch (e) { t = null; }
  var hit = t ? t.getMessages().filter(function (x) {
    return !x.isDraft() && addrOf(x.getFrom()) === cfg.FROM && x.getId() !== q.first_msg_id && x.getDate().getTime() >= since - 60000;
  }) : [];
  var entry = {logged_pt: ptStamp_(now, cfg.TZ), day: ptParts_(now, cfg.TZ).day, queue_id: q.queue_id, draft_id: q.draft_id, slot_pt: q.slot_pt};
  if (hit.length) {
    setCell_(q, 'queue_status', 'sent'); setCell_(q, 'status_note', 'recovered: Sent ' + hit[0].getId());
    entry.decision = 'SENT'; entry.reason = 'recovered after an interrupted run'; entry.sent_message_id = hit[0].getId();
  } else {
    setCell_(q, 'queue_status', 'held'); setCell_(q, 'status_note', 'uncertain send state after an interrupted run; check Sent by hand, never retry');
    entry.decision = 'HELD'; entry.reason = 'uncertain send state after an interrupted run; never retried';
  }
  appendLog_(entry);
}

/* ---------------------------------------------------------------- install (DRY_RUN trigger only) */

/** Creates the 1-minute trigger. While DRY_RUN is true the trigger can only log. Run it only per INSTALL.md. */
function install() {
  uninstall();
  ScriptApp.newTrigger('tick').timeBased().everyMinutes(1).create();
  console.log('send-queue trigger created, mode ' + (DRY_RUN ? 'DRY_RUN' : 'LIVE'));
}
function uninstall() {
  ScriptApp.getProjectTriggers().forEach(function (t) { if (t.getHandlerFunction() === 'tick') ScriptApp.deleteTrigger(t); });
}

if (typeof module !== 'undefined') module.exports = {decide: decide, normBody: normBody, parseSlot: parseSlot, addrOf: addrOf,
  CFG_DEFAULT: CFG_DEFAULT, Q_COLS: Q_COLS};
