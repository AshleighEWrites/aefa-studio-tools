/**
 * inbox-mirror.gs: a small read-only mirror of a second inbox.
 *
 * An Apps Script in your main account cannot read a second inbox, so this script runs in the second account and
 * writes a small mirror into the Mirror tab of the send queue sheet every 5 minutes:
 *   heartbeat        epoch ms of this run (send-queue.gs holds every row if older than 15 minutes)
 *   from             every outside sender address in the last 45 days, spam and trash included (in:anywhere)
 *   sent_to          every address the second inbox sent to in the last 120 days
 *   sent_today_min   minute of day of each send from the second inbox today (counts toward the caps)
 * It never sends, labels, edits or deletes mail. Scope needed: Gmail read only plus Sheets.
 */
var SHEET_ID = 'PASTE_SHEET_ID_HERE';
// CONFIG: every domain that counts as you.
var OWN = ['example.com'];
var TZ = 'America/Los_Angeles';

function addr_(s) { s = String(s || '').toLowerCase(); var m = s.match(/<([^>]+)>/); return (m ? m[1] : s).trim(); }

function mirror() {
  var froms = {}, sentTo = {}, todayMins = [];
  var today = Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd');
  GmailApp.search('in:anywhere newer_than:45d -from:me', 0, 500).forEach(function (t) {
    t.getMessages().forEach(function (m) {
      var a = addr_(m.getFrom());
      if (OWN.indexOf(a.split('@')[1]) < 0) froms[a] = true;
    });
  });
  GmailApp.search('in:sent newer_than:120d', 0, 500).forEach(function (t) {
    var inbound = false;
    t.getMessages().forEach(function (m) {
      if (m.isDraft()) return;
      var from = addr_(m.getFrom());
      if (OWN.indexOf(from.split('@')[1]) < 0) { inbound = true; return; }
      String(m.getTo()).split(',').forEach(function (x) { var a = addr_(x); if (a) sentTo[a] = true; });
      if (!inbound && Utilities.formatDate(m.getDate(), TZ, 'yyyy-MM-dd') === today) {
        var hm = Utilities.formatDate(m.getDate(), TZ, 'HH:mm').split(':');
        todayMins.push(Number(hm[0]) * 60 + Number(hm[1]));
      }
    });
  });
  var rows = [['kind', 'value'], ['heartbeat', String(Date.now())]];
  Object.keys(froms).forEach(function (a) { rows.push(['from', a]); });
  Object.keys(sentTo).forEach(function (a) { rows.push(['sent_to', a]); });
  todayMins.forEach(function (n) { rows.push(['sent_today_min', String(n)]); });
  var sh = SpreadsheetApp.openById(SHEET_ID).getSheetByName('Mirror');
  sh.clearContents();
  sh.getRange(1, 1, rows.length, 2).setValues(rows);
}

function install() {
  ScriptApp.getProjectTriggers().forEach(function (t) { if (t.getHandlerFunction() === 'mirror') ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('mirror').timeBased().everyMinutes(5).create();
  mirror();
}
