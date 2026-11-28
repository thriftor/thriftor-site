/**
 * Thriftor trial requests: receives the form on thriftor.ai, adds each
 * request to this Google Sheet, and emails it to you.
 *
 * Setup (about 5 minutes, signed in as sayed@thriftor.ai):
 *  1. Create a Google Sheet named "Thriftor leads".
 *  2. In the Sheet: Extensions > Apps Script. Delete what's there, paste
 *     this whole file, and click Save.
 *  3. Deploy > New deployment > the gear icon > Web app.
 *       Description:      Thriftor lead form
 *       Execute as:       Me (sayed@thriftor.ai)
 *       Who has access:   Anyone
 *     Click Deploy, then Authorize access and allow the permissions.
 *  4. Copy the "Web app" URL (it ends in /exec) and send it to Claude,
 *     or paste it into data-endpoint="" on the form in index.html.
 *
 * Test it: open the /exec URL in a browser. You should see
 * "Thriftor lead form is running."
 *
 * After any change to this script, use Deploy > Manage deployments >
 * edit (pencil) > Version: New version, so the same URL keeps working.
 */

var NOTIFY_TO = 'sayed@thriftor.ai';
var SHEET_NAME = 'Requests';
var HEADERS = ['Received', 'Name', 'Work email', 'Company', 'Framework',
               'Monthly model spend', 'Message', 'Page'];
var MAX_LEN = 2000;          // longest value kept from any field
var PER_EMAIL_PER_HOUR = 3;  // more than this from one address is ignored

function doGet() {
  return ContentService.createTextOutput('Thriftor lead form is running.');
}

function doPost(e) {
  try {
    var p = (e && e.parameter) || {};

    // Bots fill in the hidden "website" field; people never see it.
    if (p.website) return reply_({ ok: true });

    var lead = {
      name: clean_(p.name),
      email: clean_(p.email).toLowerCase(),
      company: clean_(p.company),
      framework: clean_(p.framework),
      spend: clean_(p.monthly_spend),
      message: clean_(p.message),
      page: clean_(p.page)
    };

    if (!lead.name || !lead.company || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(lead.email)) {
      return reply_({ ok: false, error: 'missing_fields' });
    }

    // Light flood protection per sender.
    var cache = CacheService.getScriptCache();
    var key = 'n:' + lead.email;
    var count = Number(cache.get(key) || 0);
    if (count >= PER_EMAIL_PER_HOUR) return reply_({ ok: true });
    cache.put(key, String(count + 1), 3600);

    saveRow_(lead);
    notify_(lead);
    return reply_({ ok: true });
  } catch (err) {
    console.error(err);
    return reply_({ ok: false, error: 'server_error' });
  }
}

function saveRow_(lead) {
  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sheet = ss.getSheetByName(SHEET_NAME) || ss.insertSheet(SHEET_NAME);
    if (sheet.getLastRow() === 0) {
      sheet.appendRow(HEADERS);
      sheet.setFrozenRows(1);
      sheet.getRange(1, 1, 1, HEADERS.length).setFontWeight('bold');
    }
    sheet.appendRow([new Date(), cell_(lead.name), cell_(lead.email), cell_(lead.company),
                     cell_(lead.framework), cell_(lead.spend), cell_(lead.message), cell_(lead.page)]);
  } finally {
    lock.releaseLock();
  }
}

function notify_(lead) {
  var lines = [
    'Name: ' + lead.name,
    'Work email: ' + lead.email,
    'Company: ' + lead.company,
    'Framework: ' + (lead.framework || '-'),
    'Monthly model spend: ' + (lead.spend || '-'),
    '',
    lead.message ? 'Message:\n' + lead.message : 'No message.',
    '',
    'Reply to this email to answer them directly.'
  ];
  MailApp.sendEmail({
    to: NOTIFY_TO,
    replyTo: lead.email,
    name: 'Thriftor website',
    subject: 'Trial request: ' + lead.company + ' (' + lead.name + ')',
    body: lines.join('\n')
  });
}

function clean_(v) {
  return String(v == null ? '' : v).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '').trim().slice(0, MAX_LEN);
}

// Stops a value like =HYPERLINK(...) from running as a formula in the Sheet.
function cell_(v) {
  return /^[=+\-@]/.test(v) ? "'" + v : v;
}

function reply_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
