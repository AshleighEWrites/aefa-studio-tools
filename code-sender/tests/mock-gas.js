// mock-gas.js: minimal Apps Script globals for Node tests of send-queue.gs. No network. No real Gmail.
'use strict';
const vm = require('vm');
const fs = require('fs');
const crypto = require('crypto');

function ptFormat(date, pattern) {
  const f = new Intl.DateTimeFormat('en-US', {timeZone: 'America/Los_Angeles', year: 'numeric', month: '2-digit',
    day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false, weekday: 'short'});
  const p = {};
  f.formatToParts(date).forEach(x => { p[x.type] = x.value; });
  const H = Number(p.hour) % 24;
  const mon = new Intl.DateTimeFormat('en-US', {timeZone: 'America/Los_Angeles', month: 'short'}).format(date);
  if (pattern === 'yyyy-MM-dd') return `${p.year}-${p.month}-${p.day}`;
  if (pattern === 'HH:mm') return `${String(H).padStart(2, '0')}:${p.minute}`;
  if (pattern === 'EEE MMM d yyyy h:mm a') {
    const h12 = H % 12 === 0 ? 12 : H % 12;
    return `${p.weekday} ${mon} ${Number(p.day)} ${p.year} ${h12}:${p.minute} ${H < 12 ? 'AM' : 'PM'}`;
  }
  throw new Error('mock formatDate pattern ' + pattern);
}

class Sheet {
  constructor(values) { this.values = values.map(r => r.slice()); }
  getDataRange() { const v = this.values; return {getValues: () => v.map(r => r.slice())}; }
  appendRow(r) { this.values.push(r.slice()); }
  clearContents() { this.values = []; }
  getRange(r, c, nr, nc) {
    const self = this;
    return {
      setValue(v) { while (self.values.length < r) self.values.push([]); self.values[r - 1][c - 1] = v; },
      setValues(vs) { for (let i = 0; i < (nr || 1); i++) { self.values[r - 1 + i] = self.values[r - 1 + i] || []; for (let j = 0; j < (nc || 1); j++) self.values[r - 1 + i][c - 1 + j] = vs[i][j]; } }
    };
  }
}

/** Mailbox model: messages [{id, threadId, from, to, cc, bcc, subject, date(ms), labels[], body, attachments}],
 *  drafts {draftId: messageId}. search() understands only the query shapes send-queue.gs uses. */
class Mailbox {
  constructor(messages, drafts, opts) {
    this.messages = messages; this.drafts = drafts; this.sendCalls = []; this.opts = opts || {};
    this.nowMs = () => this.opts.nowMs || Date.now();
  }
  addr(s) { s = String(s || '').toLowerCase(); const m = s.match(/<([^>]+)>/); return (m ? m[1] : s).trim(); }
  isDraftMsg(m) { return m.labels.indexOf('DRAFT') >= 0; }
  msgObj(m) {
    const mb = this;
    return {
      getId: () => m.id, getFrom: () => m.from, getTo: () => m.to, getCc: () => m.cc || '', getBcc: () => m.bcc || '',
      getSubject: () => m.subject, getDate: () => new Date(m.date), getPlainBody: () => m.body || '',
      getAttachments: () => new Array(m.attachments || 0).fill({}), isDraft: () => mb.isDraftMsg(m),
      getThread: () => mb.threadObj(m.threadId)
    };
  }
  threadObj(id) {
    const mb = this;
    return {getId: () => id, getMessages: () => mb.messages.filter(m => m.threadId === id).sort((a, b) => a.date - b.date).map(m => mb.msgObj(m))};
  }
  getDraft(id) {
    const mid = this.drafts[id];
    const m = mid && this.messages.find(x => x.id === mid && this.isDraftMsg(x));
    if (!m) throw new Error('Draft not found: ' + id);
    const mb = this;
    return {getId: () => id, getMessage: () => mb.msgObj(m), send: () => mb.sendDraft(id)};
  }
  sendDraft(id) {
    this.sendCalls.push(id);
    if (this.opts.forbidSend) throw new Error('send() called in a test that forbids sending: ' + id);
    const mid = this.drafts[id];
    const m = this.messages.find(x => x.id === mid);
    m.labels = ['SENT']; m.id = 'sent-' + id; m.date = this.nowMs();
    delete this.drafts[id];
    return this.msgObj(m);
  }
  getThreadById(id) {
    if (!this.messages.some(m => m.threadId === id)) return null;
    return this.threadObj(id);
  }
  search(q) {
    let m;
    const uniqThreads = msgs => [...new Set(msgs.map(x => x.threadId))].map(t => this.threadObj(t));
    const nonDraft = this.messages.filter(x => !this.isDraftMsg(x));
    if ((m = q.match(/^in:drafts to:(\S+)$/))) return uniqThreads(this.messages.filter(x => this.isDraftMsg(x) && this.addr(x.to).split(',').indexOf(m[1]) >= 0));
    if ((m = q.match(/^in:anywhere from:mailer-daemon "(.+)"$/))) return uniqThreads(nonDraft.filter(x => /mailer-daemon|postmaster/i.test(x.from) && String(x.body).toLowerCase().indexOf(m[1]) >= 0));
    if ((m = q.match(/^in:anywhere from:(\S+)$/))) {
      const k = m[1];
      return uniqThreads(nonDraft.filter(x => { const a = this.addr(x.from); return k.indexOf('@') >= 0 ? a === k : a.split('@')[1] === k; }));
    }
    if ((m = q.match(/^in:sent to:(\S+)$/))) return uniqThreads(nonDraft.filter(x => x.labels.indexOf('SENT') >= 0 && this.addr(x.to) === m[1]));
    if ((m = q.match(/^in:sent newer_than:2d from:(\S+)/))) {
      const cut = this.nowMs() - 2 * 86400000;
      return uniqThreads(nonDraft.filter(x => x.labels.indexOf('SENT') >= 0 && this.addr(x.from) === m[1] && x.date >= cut));
    }
    throw new Error('mock search: unsupported query ' + q);
  }
}

function makeEnv(opts) {
  const tabs = {};
  Object.keys(opts.tabs).forEach(k => { tabs[k] = new Sheet(opts.tabs[k]); });
  const mailbox = opts.mailbox;
  const lockState = opts.lockState || {held: false};
  const logs = [];
  const triggers = [];
  const ctx = {
    console: {log: (...a) => logs.push(a.join(' '))},
    JSON, Math, Date, Object, String, Number, Array, RegExp, Error, isNaN, parseInt,
    SpreadsheetApp: {getActiveSpreadsheet: () => ({getSheetByName: n => tabs[n] || null}), flush: () => {}},
    GmailApp: {getDraft: id => mailbox.getDraft(id), getThreadById: id => mailbox.getThreadById(id),
      search: (q, s, n) => mailbox.search(q)},
    LockService: {getScriptLock: () => ({tryLock: () => { if (lockState.held) return false; lockState.held = true; return true; },
      releaseLock: () => { lockState.held = false; }})},
    Utilities: {
      formatDate: (d, tz, p) => ptFormat(d, p),
      computeDigest: (alg, s) => Array.from(crypto.createHash('sha256').update(s, 'utf8').digest()).map(b => (b > 127 ? b - 256 : b)),
      DigestAlgorithm: {SHA_256: 'SHA_256'}, Charset: {UTF_8: 'UTF_8'}
    },
    ScriptApp: {getProjectTriggers: () => triggers, deleteTrigger: t => triggers.splice(triggers.indexOf(t), 1),
      newTrigger: h => ({timeBased: () => ({everyMinutes: n => ({create: () => triggers.push({h, n, getHandlerFunction: () => h})})})})},
    PropertiesService: {getScriptProperties: () => ({getProperty: () => null, setProperty: () => {}})}
  };
  vm.createContext(ctx);
  let src = fs.readFileSync(opts.gsPath, 'utf8');
  if (opts.liveSandbox) src = src.replace(/^var DRY_RUN = true;/m, 'var DRY_RUN = false;');
  vm.runInContext(src, ctx, {filename: 'send-queue.gs'});
  return {ctx, tabs, mailbox, logs, triggers, lockState};
}

module.exports = {makeEnv, Mailbox, Sheet, ptFormat};
