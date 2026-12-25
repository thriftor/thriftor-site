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
 *
 * Thriftor's own agents (thriftor-agents) use the same URL to read new
 * requests and to leave reply drafts in a "Drafts" tab. Nothing is ever
 * sent from here: a person reads, edits and sends every draft. To turn it on:
 *  5. Project Settings (gear) > Script Properties > Add script property:
 *       Property: AGENT_TOKEN   Value: a long random string (40+ characters)
 *     Put the same string in AWS Parameter Store as /thriftor-agents/LEADS_SHEET_TOKEN.
 *  6. Deploy a new version (as above). Without AGENT_TOKEN, the agents are refused.
 *
 * The agents' two AI employees (Evaluation Statistician, Routing Engineer)
 * also use an "Approvals" tab: every certification, routing plan and drift
 * event waits there. Pick approve or reject in the Decision column; the sheet
 * records who decided and when, and the agents act on it within 15 minutes.
 *  7. In this editor, choose installApprovals in the function list and click
 *     Run, once, signed in as sayed@thriftor.ai. It records approvers by their
 *     real sign-in and locks the "Decided by" and "Decided at" columns, so
 *     nobody can type a name there. Run it again if the tab is ever recreated.
 *     A decision without a name at thriftor.ai is never acted on.
 */

var NOTIFY_TO = 'sayed@thriftor.ai';
var SHEET_NAME = 'Requests';
var HEADERS = ['Received', 'Name', 'Work email', 'Company', 'Framework',
               'Monthly model spend', 'Message', 'Page'];
var MAX_LEN = 2000;          // longest value kept from any field
var PER_EMAIL_PER_HOUR = 3;  // more than this from one address is ignored
var EMAILS_PER_HOUR = 20;    // requests that also send you an email; the rest are only in the Sheet
var ROWS_PER_HOUR = 100;     // beyond this it's a flood: the website asks people to email instead
var MIN_FILL_MS = 3000;      // faster than this after page load = a bot
var BLOCK_PERSONAL = false;  // true = turn away Gmail, Outlook.com and similar
var DRAFTS_SHEET = 'Drafts';
var DRAFT_HEADERS = ['Created', 'Agent', 'Kind', 'About', 'To', 'Subject', 'Body', 'Notes', 'Status'];
var DRAFT_MAX_LEN = 20000;   // drafts carry research notes, so they may be longer
var MAX_LEADS = 200;         // most leads returned in one call
var APPROVALS_SHEET = 'Approvals';
var APPROVAL_HEADERS = ['ID', 'Created', 'Kind', 'Step', 'Summary', 'Evidence', 'For', 'Status',
                        'Decision', 'Decided by', 'Decided at', 'Note'];
var DECISION_COL = 9;
var PROSPECTS_SHEET = 'Prospects';
var PROSPECT_HEADERS = ['Order', 'Group', 'Company', 'Contact', 'Title', 'Channel', 'Address', 'Angle',
                        'Status', 'Note', 'Updated'];        // people own Decision, Decided by, Decided at, Note (columns 9-12)

// Personal inboxes: fine for people, but we ask for a work email.
var PERSONAL_DOMAINS = [
  'gmail.com', 'googlemail.com', 'yahoo.com', 'ymail.com', 'rocketmail.com', 'hotmail.com',
  'outlook.com', 'live.com', 'msn.com', 'aol.com', 'icloud.com', 'me.com', 'mac.com',
  'proton.me', 'protonmail.com', 'pm.me', 'gmx.com', 'gmx.net', 'gmx.de', 'mail.com',
  'yandex.com', 'yandex.ru', 'qq.com', '163.com', '126.com', 'hey.com', 'fastmail.com',
  'web.de', 'mail.ru', 'inbox.com', 'zohomail.com', 'tutanota.com', 'tuta.io'
];

// Throwaway inboxes that exist only to dodge forms like this one.
var DISPOSABLE_DOMAINS = [
  'mailinator.com', 'guerrillamail.com', 'guerrillamail.net', 'sharklasers.com', 'grr.la',
  '10minutemail.com', '10minutemail.net', 'temp-mail.org', 'tempmail.com', 'tempmail.net',
  'tempmailo.com', 'yopmail.com', 'yopmail.net', 'trashmail.com', 'trashmail.de',
  'getnada.com', 'nada.email', 'dispostable.com', 'maildrop.cc', 'throwawaymail.com',
  'fakeinbox.com', 'mintemail.com', 'emailondeck.com', 'mohmal.com', 'mailnesia.com',
  'spamgourmet.com', 'mytemp.email', 'tempinbox.com', 'burnermail.io', 'moakt.com',
  'mailcatch.com', 'inboxkitten.com', 'mail.tm', 'tmpmail.org', 'discard.email'
];

function doGet(e) {
  // Nothing is read here: a token in a web address ends up in logs. Agents use POST.
  return ContentService.createTextOutput('Thriftor lead form is running.');
}

function doPost(e) {
  try {
    var p = (e && e.parameter) || {};

    // Thriftor's own agents reading new requests and decisions.
    if (p.action === 'leads') {
      if (!agentAllowed_(p.token)) return reply_({ ok: false, error: 'unauthorized' });
      return reply_({ ok: true, leads: leadsSince_(Number(p.since || 0), Number(p.after || 0)) });
    }
    if (p.action === 'approvals') {
      if (!agentAllowed_(p.token)) return reply_({ ok: false, error: 'unauthorized' });
      return reply_({ ok: true, approvals: listApprovals_() });
    }
    // Thriftor's own agents leaving a draft for review (never a send).
    if (p.action === 'draft') {
      if (!agentAllowed_(p.token)) return reply_({ ok: false, error: 'unauthorized' });
      saveDraft_(p);
      return reply_({ ok: true });
    }
    // The researcher keeping the Prospects tab up to date (one row per queued lead).
    if (p.action === 'prospect') {
      if (!agentAllowed_(p.token)) return reply_({ ok: false, error: 'unauthorized' });
      saveProspect_(p);
      return reply_({ ok: true });
    }
    // The AI employees adding or updating an approval (never its decision).
    if (p.action === 'approval') {
      if (!agentAllowed_(p.token)) return reply_({ ok: false, error: 'unauthorized' });
      saveApproval_(p);
      return reply_({ ok: true });
    }

    // Bots fill in the hidden "website" field; people never see it.
    if (p.website) return reply_({ ok: true });
    // So do forms sent faster than a person can type.
    var elapsed = Number(p.t || 0);
    if (elapsed > 0 && elapsed < MIN_FILL_MS) return reply_({ ok: true });
    // The website always says how long the form was open. No time = not the website.
    if (!(elapsed > 0)) return reply_({ ok: false, error: 'try_email' });

    var lead = {
      name: line_(p.name),
      email: line_(p.email).toLowerCase(),
      company: line_(p.company),
      framework: line_(p.framework),
      spend: line_(p.monthly_spend),
      message: clean_(p.message),
      page: line_(p.page)
    };

    if (!lead.name || !lead.company || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(lead.email)) {
      return reply_({ ok: false, error: 'missing_fields' });
    }

    var domainProblem = checkDomain_(lead.email.split('@').pop());
    if (domainProblem) return reply_({ ok: false, error: domainProblem });

    // Light flood protection per sender.
    var cache = CacheService.getScriptCache();
    var key = 'n:' + lead.email;
    var count = Number(cache.get(key) || 0);
    if (count >= PER_EMAIL_PER_HOUR) return reply_({ ok: true });
    cache.put(key, String(count + 1), 3600);
    // And overall, for floods that change the address every time.
    var hour = 'all:' + Math.floor(Date.now() / 3600000);
    var total = Number(cache.get(hour) || 0) + 1;
    cache.put(hour, String(total), 3600);
    if (total > ROWS_PER_HOUR) return reply_({ ok: false, error: 'try_email' });

    saveRow_(lead);
    if (total <= EMAILS_PER_HOUR) notify_(lead, total === EMAILS_PER_HOUR);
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

// The agents' token, from Script Properties. No token set = no agent access.
function agentAllowed_(given) {
  var want = PropertiesService.getScriptProperties().getProperty('AGENT_TOKEN') || '';
  given = String(given || '');
  if (want.length < 20 || given.length !== want.length) return false;
  var diff = 0;
  for (var i = 0; i < want.length; i++) diff |= want.charCodeAt(i) ^ given.charCodeAt(i);
  return diff === 0;
}

// Requests in rows after `since` (row 1 is the header) received at or after
// `after` (seconds since 1970; 0 = all), oldest first.
function leadsSince_(since, after) {
  var sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SHEET_NAME);
  if (!sheet || sheet.getLastRow() < 2) return [];
  var first = Math.max(2, Math.floor(since) + 1);
  var end = sheet.getLastRow();
  if (first > end) return [];
  if (after > 0) {
    // Skip what the agent has seen. New requests are always added at the end.
    var times = sheet.getRange(first, 1, end - first + 1, 1).getValues();
    var i = 0;
    while (i < times.length && times[i][0] instanceof Date && times[i][0].getTime() < after * 1000 - 1) i++;
    first += i;
    if (first > end) return [];
  }
  var last = Math.min(end, first + MAX_LEADS - 1);
  var values = sheet.getRange(first, 1, last - first + 1, HEADERS.length).getValues();
  return values.map(function (r, i) {
    var lead = { row: first + i };
    for (var c = 0; c < HEADERS.length; c++) {
      var v = r[c];
      lead[HEADERS[c]] = v instanceof Date ? v.toISOString() : String(v);
    }
    return lead;
  });
}

function saveDraft_(p) {
  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sheet = ss.getSheetByName(DRAFTS_SHEET) || ss.insertSheet(DRAFTS_SHEET);
    if (sheet.getLastRow() === 0) {
      sheet.appendRow(DRAFT_HEADERS);
      sheet.setFrozenRows(1);
      sheet.getRange(1, 1, 1, DRAFT_HEADERS.length).setFontWeight('bold');
    }
    var long = function (v) { return cell_(String(v == null ? '' : v).slice(0, DRAFT_MAX_LEN)); };
    sheet.appendRow([new Date(), cell_(clean_(p.agent)), cell_(clean_(p.kind)), cell_(clean_(p.ref)),
                     cell_(clean_(p.to)), cell_(clean_(p.subject)), long(p.body), long(p.notes),
                     cell_(clean_(p.status)) || 'to review']);
  } finally {
    lock.releaseLock();
  }
}

function approvalsSheet_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sheet = ss.getSheetByName(APPROVALS_SHEET);
  if (!sheet) {
    sheet = ss.insertSheet(APPROVALS_SHEET);
    sheet.appendRow(APPROVAL_HEADERS);
    sheet.setFrozenRows(1);
    sheet.getRange(1, 1, 1, APPROVAL_HEADERS.length).setFontWeight('bold');
    var rule = SpreadsheetApp.newDataValidation().requireValueInList(['approve', 'reject'], true)
      .setAllowInvalid(false).build();
    sheet.getRange(2, DECISION_COL, 999, 1).setDataValidation(rule);
  }
  return sheet;
}

function listApprovals_() {
  var sheet = approvalsSheet_();
  if (sheet.getLastRow() < 2) return [];
  var values = sheet.getRange(2, 1, sheet.getLastRow() - 1, APPROVAL_HEADERS.length).getValues();
  return values.filter(function (r) { return r[0] !== ''; }).map(function (r) {
    var row = {};
    for (var c = 0; c < APPROVAL_HEADERS.length; c++) {
      row[APPROVAL_HEADERS[c]] = r[c] instanceof Date ? r[c].toISOString() : String(r[c]);
    }
    return row;
  });
}

// Adds a row, or updates the agent-owned columns of an existing one. The
// Decision columns belong to people and are never overwritten.
function saveApproval_(p) {
  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var sheet = approvalsSheet_();
    var id = clean_(p.id);
    if (!/^[0-9]+$/.test(id)) throw new Error('bad approval id');
    var long = function (v) { return cell_(String(v == null ? '' : v).slice(0, DRAFT_MAX_LEN)); };
    var agentCols = [id, new Date(), cell_(clean_(p.kind)), cell_(clean_(p.step)), long(p.summary),
                     cell_(clean_(p.evidence)), cell_(clean_(p.for_whom)), cell_(clean_(p.status))];
    var last = sheet.getLastRow();
    if (last >= 2) {
      var ids = sheet.getRange(2, 1, last - 1, 1).getValues();
      for (var i = 0; i < ids.length; i++) {
        if (String(ids[i][0]) === id) {
          var created = sheet.getRange(i + 2, 2).getValue();
          agentCols[1] = created || agentCols[1];
          sheet.getRange(i + 2, 1, 1, agentCols.length).setValues([agentCols]);
          return;
        }
      }
    }
    sheet.appendRow(agentCols.concat(['', '', '', '']));
  } finally {
    lock.releaseLock();
  }
}

function saveProspect_(p) {
  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sheet = ss.getSheetByName(PROSPECTS_SHEET);
    if (!sheet) {
      sheet = ss.insertSheet(PROSPECTS_SHEET);
      sheet.appendRow(PROSPECT_HEADERS);
      sheet.setFrozenRows(1);
      sheet.getRange(1, 1, 1, PROSPECT_HEADERS.length).setFontWeight('bold');
    }
    var order = clean_(p.order);
    if (!/^[0-9]+$/.test(order)) throw new Error('bad order');
    var row = [Number(order), cell_(clean_(p.group)), cell_(clean_(p.company)), cell_(clean_(p.contact)),
               cell_(clean_(p.title)), cell_(clean_(p.channel)), cell_(clean_(p.address)), cell_(clean_(p.angle)),
               cell_(clean_(p.status)), cell_(clean_(p.note)), new Date()];
    var last = sheet.getLastRow();
    if (last >= 2) {
      var orders = sheet.getRange(2, 1, last - 1, 1).getValues();
      for (var i = 0; i < orders.length; i++) {
        if (String(orders[i][0]) === order) {
          sheet.getRange(i + 2, 1, 1, row.length).setValues([row]);
          return;
        }
      }
    }
    sheet.appendRow(row);
  } finally {
    lock.releaseLock();
  }
}

// Run once by hand (step 7): records approvers by their real sign-in, and
// locks the columns that say who decided and when.
function installApprovals() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'approvalEdited') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('approvalEdited').forSpreadsheet(ss).onEdit().create();
  var sheet = approvalsSheet_();
  var label = 'Filled in by the script: who decided, and when';
  sheet.getProtections(SpreadsheetApp.ProtectionType.RANGE).forEach(function (p) {
    if (p.getDescription() === label) p.remove();
  });
  var lock = sheet.getRange(1, DECISION_COL + 1, sheet.getMaxRows(), 2).protect().setDescription(label);
  lock.removeEditors(lock.getEditors()); // the owner always keeps access
  if (lock.canDomainEdit()) lock.setDomainEdit(false);
  console.log('Approvals are set up. Pick a decision in the Approvals tab to check that your address appears.');
}

// When someone picks a decision, record who and when. Runs as an installed
// trigger (see installApprovals): a simple onEdit often can't see who edited.
function approvalEdited(e) {
  var range = e.range;
  var sheet = range.getSheet();
  if (sheet.getName() !== APPROVALS_SHEET) return;
  if (range.getColumn() > DECISION_COL || range.getLastColumn() < DECISION_COL) return;
  var top = Math.max(2, range.getRow());
  var rows = range.getLastRow() - top + 1; // a paste or a fill can change several
  if (rows < 1) return;
  var who = '';
  try { who = (e.user && e.user.getEmail()) || ''; } catch (err) {}
  var decisions = sheet.getRange(top, DECISION_COL, rows, 1).getValues();
  var now = new Date();
  sheet.getRange(top, DECISION_COL + 1, rows, 2).setValues(decisions.map(function (d) {
    return d[0] === '' ? ['', ''] : [who, now]; // no name = the agents won't act on it
  }));
}

function notify_(lead, lastThisHour) {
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
  if (lastThisHour) lines.push('', 'This is the ' + EMAILS_PER_HOUR + 'th request this hour. Any more go to the Sheet without an email.');
  MailApp.sendEmail({
    to: NOTIFY_TO,
    replyTo: lead.email,
    name: 'Thriftor website',
    subject: line_('Trial request: ' + lead.company + ' (' + lead.name + ')'),
    body: lines.join('\n')
  });
}

// Returns null when the domain looks like a real work domain, or an error code.
function checkDomain_(domain) {
  domain = String(domain || '').toLowerCase();
  if (!/^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(domain)) return 'bad_domain';
  if (matches_(domain, DISPOSABLE_DOMAINS)) return 'disposable_email';
  if (BLOCK_PERSONAL && matches_(domain, PERSONAL_DOMAINS)) return 'personal_email';
  return hasMailServer_(domain) ? null : 'bad_domain';
}

function matches_(domain, list) {
  for (var i = 0; i < list.length; i++) {
    if (domain === list[i] || domain.slice(-(list[i].length + 1)) === '.' + list[i]) return true;
  }
  return false;
}

// Asks public DNS whether the domain can receive email (an MX record, or
// failing that an address record). If DNS can't be reached, it lets the
// request through rather than lose a real lead.
function hasMailServer_(domain) {
  var cache = CacheService.getScriptCache();
  var hit = cache.get('mx:' + domain);
  if (hit) return hit === 'yes';
  var ok = true;
  try {
    ok = dnsHas_(domain, 'MX', 15) || dnsHas_(domain, 'A', 1);
  } catch (err) {
    console.warn('DNS check skipped for ' + domain + ': ' + err);
    return true;
  }
  cache.put('mx:' + domain, ok ? 'yes' : 'no', 21600);
  return ok;
}

function dnsHas_(domain, type, code) {
  var res = UrlFetchApp.fetch('https://dns.google/resolve?name=' + encodeURIComponent(domain) + '&type=' + type,
                              { muteHttpExceptions: true });
  if (res.getResponseCode() !== 200) throw new Error('DNS lookup failed: ' + res.getResponseCode());
  var data = JSON.parse(res.getContentText());
  if (data.Status === 3) return false; // the domain doesn't exist
  return (data.Answer || []).some(function (a) { return a.type === code; });
}

function clean_(v) {
  return String(v == null ? '' : v).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '').trim().slice(0, MAX_LEN);
}

// One line only: these end up in an email's subject and reply address.
function line_(v) {
  return clean_(v).replace(/\s+/g, ' ');
}

// Stops a value like =HYPERLINK(...) from running as a formula in the Sheet.
function cell_(v) {
  return /^[=+\-@\t\r\n]/.test(v) ? "'" + v : v;
}

function reply_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
