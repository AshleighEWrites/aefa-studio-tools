// Node tests for send-queue.gs against a made-up mailbox (tests/mock-gas.js). No network, no real Gmail.
'use strict';
const path = require('path');
const crypto = require('crypto');
const {makeEnv, Mailbox} = require('./mock-gas');

const GS = path.join(__dirname, '..', 'src', 'send-queue.gs');
const FROM = 'studio@example.com';
const DAY = '2026-03-10';
const normBody = (s) => s.replace(/\r\n?/g, '\n').split('\n').map(l => l.replace(/[ \t\u00a0]+$/, '')).join('\n').replace(/^\n+/, '').replace(/\n+$/, '');
const SHA256 = (s) => crypto.createHash('sha256').update(normBody(s), 'utf8').digest('hex');

const Q_COLS = ['queue_id', 'day', 'slot_pt', 'kind', 'name', 'to', 'subject', 'thread_id', 'draft_id', 'draft_message_id',
  'first_msg_id', 'body_norm_sha256', 'stored_plain_sha256', 'approval_file', 'approval_line', 'approval_words',
  'approval_line_sha256', 'readback_file', 'readback_line', 'readback_line_sha256', 'package_ref',
  'source_folder', 'source_row', 'note', 'queue_status', 'status_note', 'dry_decision'];
const LOG_COLS = ['logged_pt', 'day', 'queue_id', 'draft_id', 'slot_pt', 'decision', 'reason', 'sent_message_id', 'mode'];

const NAMES = ['alex', 'blair', 'casey', 'drew', 'emery'];

/** Epoch ms of a wall clock time in America/Los_Angeles (handles PST and PDT). */
function ptMs(day, hhmm) {
  const guess = new Date(`${day}T${hhmm}:00Z`);
  const parts = new Intl.DateTimeFormat('en-US', {timeZone: 'America/Los_Angeles', timeZoneName: 'shortOffset'}).formatToParts(guess);
  const off = parts.find(p => p.type === 'timeZoneName').value.replace('GMT', '') || '+0';
  const sign = off.startsWith('-') ? '-' : '+';
  const [h, m] = off.replace(/[+-]/, '').split(':');
  return new Date(`${day}T${hhmm}:00${sign}${h.padStart(2, '0')}:${(m || '00').padStart(2, '0')}`).getTime();
}

/** Five made-up first-email drafts, slots 09:11, 10:11, 11:11, 12:11, 13:11. */
function scenarioData(opts = {}) {
  const messages = [], drafts = {}, rows = [Q_COLS.slice()];
  NAMES.forEach((name, i) => {
    const n = i + 1;
    const body = `Hi ${name},\n\nHere is the note from the studio.\n\nAll the best,\n`;
    const msgId = `m${n}`, draftId = `d${n}`, threadId = `t${n}`;
    const to = `${name}@example.net`;
    messages.push({id: msgId, threadId, from: FROM, to, subject: `${name}, a note from the studio`,
      date: ptMs('2026-03-09', '12:00'), labels: ['DRAFT'], body, attachments: 0});
    drafts[draftId] = msgId;
    const row = {queue_id: `q${n}`, day: DAY, slot_pt: `${DAY} ${String(8 + n).padStart(2, '0')}:11`, kind: 'first',
      name, to, subject: `${name}, a note from the studio`, thread_id: threadId, draft_id: draftId,
      draft_message_id: msgId, first_msg_id: '', body_norm_sha256: SHA256(body), stored_plain_sha256: SHA256(body),
      approval_file: 'approvals/example.md', approval_line: String(n), approval_words: 'yes, send it',
      approval_line_sha256: SHA256(`approval ${n}`), readback_file: 'readback/example.md', readback_line: String(n),
      readback_line_sha256: SHA256(`readback ${n}`), package_ref: '', source_folder: '', source_row: '',
      note: '', queue_status: 'armed', status_note: '', dry_decision: ''};
    Object.assign(row, (opts.rowOver && opts.rowOver[`q${n}`]) || {});
    rows.push(Q_COLS.map(c => row[c]));
  });
  const nowMs = opts.nowMs;
  const tabs = {
    Queue: rows,
    Config: [['key', 'value'], ['PAUSE_ALL', opts.pauseAll ? 'TRUE' : 'FALSE']],
    Dnc: [['address', 'note']].concat((opts.dnc || []).map(a => [a, 'example'])),
    Holds: [['key', 'type', 'reason']].concat(opts.holds || []),
    Sync: [['key', 'value'], ['synced_at_ms', String(opts.syncAt !== undefined ? opts.syncAt : nowMs - 3600000)]],
    Mirror: [['kind', 'value'], ['heartbeat', String(opts.mirrorAt !== undefined ? opts.mirrorAt : nowMs - 60000)]]
      .concat((opts.mirrorFrom || []).map(a => ['from', a])),
    Log: [LOG_COLS.slice()],
  };
  const mailbox = new Mailbox(messages, drafts, {nowMs, forbidSend: !opts.liveSandbox});
  return makeEnv({gsPath: GS, tabs, mailbox, liveSandbox: opts.liveSandbox});
}

function col(tab, name) { return tab.values[0].indexOf(name); }
function cell(env, id, name) {
  const t = env.tabs.Queue, r = t.values.find(x => x[0] === id);
  return r[col(t, name)];
}
function logFor(env, id) { return env.tabs.Log.values.slice(1).filter(r => r[2] === id); }
function tick(env, day, hhmm) { env.mailbox.opts.nowMs = ptMs(day, hhmm); return env.ctx.runQueue(new Date(ptMs(day, hhmm))); }

/** One tick at the given time, looking at one row's last log line. */
function oneRow(id, hhmm, opts = {}) {
  const env = scenarioData(Object.assign({nowMs: ptMs(DAY, hhmm)}, opts));
  tick(env, DAY, hhmm);
  const l = logFor(env, id);
  const last = l.length ? l[l.length - 1] : [];
  return {env, decision: last[5] || 'NONE', reason: last[6] || ''};
}

const tests = [];
const test = (name, fn) => tests.push([name, fn]);
function assert(cond, msg) { if (!cond) throw new Error(msg || 'assertion failed'); }

test('DRY_RUN is true in the source', () => {
  const src = require('fs').readFileSync(GS, 'utf8');
  assert(/^var DRY_RUN = true;/m.test(src), 'DRY_RUN constant missing');
});
test('a due row would send in dry run, and nothing is sent', () => {
  const r = oneRow('q1', '09:11');
  assert(r.decision === 'WOULD SEND', r.decision + ' ' + r.reason);
  assert(r.env.mailbox.sendCalls.length === 0, 'send() was called');
  assert(cell(r.env, 'q1', 'dry_decision') === 'WOULD SEND');
  assert(cell(r.env, 'q1', 'queue_status') === 'armed', 'status changed in dry run');
});
test('a row before its slot waits', () => {
  const r = oneRow('q1', '09:05');
  assert(r.decision === 'NONE', r.decision);
});
test('late past the grace window holds', () => {
  const r = oneRow('q1', '09:20');
  assert(r.decision === 'WOULD HOLD' && /after slot/.test(r.reason), r.decision + ' ' + r.reason);
});
test('PAUSE_ALL holds', () => {
  const r = oneRow('q1', '09:11', {pauseAll: true});
  assert(r.decision === 'WOULD HOLD' && /PAUSE_ALL/.test(r.reason), r.reason);
});
test('a stale sync holds', () => {
  const r = oneRow('q1', '09:11', {syncAt: ptMs(DAY, '09:11') - 30 * 3600000});
  assert(r.decision === 'WOULD HOLD' && /sync stale/.test(r.reason), r.reason);
});
test('a stale second inbox mirror holds', () => {
  const r = oneRow('q1', '09:11', {mirrorAt: ptMs(DAY, '09:11') - 60 * 60000});
  assert(r.decision === 'WOULD HOLD' && /mirror stale/.test(r.reason), r.reason);
});
test('do-not-contact holds', () => {
  const r = oneRow('q1', '09:11', {dnc: ['alex@example.net']});
  assert(r.decision === 'WOULD HOLD' && /do-not-contact/.test(r.reason), r.reason);
});
test('a holds list entry holds', () => {
  const r = oneRow('q1', '09:11', {holds: [['alex@example.net', 'address', 'example hold']]});
  assert(r.decision === 'WOULD HOLD' && /holds list/.test(r.reason), r.reason);
});
test('a reply in the second inbox holds', () => {
  const r = oneRow('q1', '09:11', {mirrorFrom: ['alex@example.net']});
  assert(r.decision === 'WOULD HOLD' && /reply/.test(r.reason), r.reason);
});
test('missing approval reference holds', () => {
  const r = oneRow('q1', '09:11', {rowOver: {q1: {approval_words: ''}}});
  assert(r.decision === 'WOULD HOLD' && /approval/.test(r.reason), r.reason);
});
test('changed draft body holds', () => {
  const r = oneRow('q1', '09:11', {rowOver: {q1: {body_norm_sha256: SHA256('something else')}}});
  assert(r.decision === 'WOULD HOLD' && /sha/.test(r.reason), r.reason);
});
test('a slot on :00 holds', () => {
  const r = oneRow('q1', '09:00', {rowOver: {q1: {slot_pt: `${DAY} 09:00`}}});
  assert(r.decision === 'WOULD HOLD' && /:00/.test(r.reason), r.reason);
});
test('a slot before the send window holds', () => {
  const r = oneRow('q1', '07:11', {rowOver: {q1: {slot_pt: `${DAY} 07:11`}}});
  assert(r.decision === 'WOULD HOLD' && /window/.test(r.reason), r.reason);
});
test('a holiday holds', () => {
  const env = scenarioData({nowMs: ptMs('2026-12-25', '09:11'),
    rowOver: Object.fromEntries([1, 2, 3, 4, 5].map(n => [`q${n}`, {slot_pt: `2026-12-25 0${8 + n}:11`, day: '2026-12-25'}]))});
  tick(env, '2026-12-25', '09:11');
  const l = logFor(env, 'q1');
  assert(l.length && l[0][5] === 'WOULD HOLD' && /day off/.test(l[0][6]), JSON.stringify(l));
});
test('hourly cap of 1 holds a second row in the same hour', () => {
  const env = scenarioData({nowMs: ptMs(DAY, '09:13'), rowOver: {q2: {slot_pt: `${DAY} 09:13`}}});
  tick(env, DAY, '09:13');   // q1 at 09:11 and q2 at 09:13 are both due, same hour
  const logs = env.tabs.Log.values.slice(1);
  const sent = logs.filter(l => l[5] === 'WOULD SEND');
  const held = logs.filter(l => l[5] === 'WOULD HOLD' && /hour/.test(l[6]));
  assert(sent.length === 1 && held.length === 1, `send ${sent.length} held ${held.length}: ${JSON.stringify(logs)}`);
});
test('a hold is logged once, never retried', () => {
  const env = scenarioData({nowMs: ptMs(DAY, '09:11'), pauseAll: true});
  tick(env, DAY, '09:11'); tick(env, DAY, '09:12'); tick(env, DAY, '09:13');
  assert(logFor(env, 'q1').length === 1, 'logged ' + logFor(env, 'q1').length);
});
test('live sandbox: sends once and never twice', () => {
  const env = scenarioData({nowMs: ptMs(DAY, '09:11'), liveSandbox: true});
  tick(env, DAY, '09:11');
  assert(env.mailbox.sendCalls.length === 1, 'sends ' + env.mailbox.sendCalls.length);
  assert(cell(env, 'q1', 'queue_status') === 'sent');
  tick(env, DAY, '09:12');
  assert(env.mailbox.sendCalls.length === 1, 'sent twice');
});
test('install creates one 1-minute trigger', () => {
  const env = scenarioData({nowMs: ptMs(DAY, '09:11')});
  env.ctx.install(); env.ctx.install();
  assert(env.triggers.length === 1 && env.triggers[0].n === 1);
});
test('pure helpers', () => {
  const env = scenarioData({nowMs: ptMs(DAY, '09:11')});
  const {parseSlot, normBody, addrOf} = env.ctx;
  assert(parseSlot('2026-03-10 09:11').min === 551);
  assert(parseSlot('bad') === null);
  assert(normBody('\r\nHi  \r\n') === 'Hi');
  assert(addrOf('Alex <ALEX@Example.net>') === 'alex@example.net');
});

let pass = 0, fail = 0;
for (const [name, fn] of tests) {
  try { fn(); pass++; console.log('ok   ' + name); }
  catch (e) { fail++; console.log('FAIL ' + name + ': ' + e.message); }
}
console.log(`code-sender tests: ${pass} pass, ${fail} fail`);
process.exit(fail ? 1 : 0);
