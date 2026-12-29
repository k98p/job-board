// Receives the hourly update from GitHub and rewrites the "Jobs" tab.
// Your Status and Notes columns are kept. Jobs you marked stay even after they close.
var HEAD = ['Score', 'Company', 'Job', 'Role', 'Where', 'Experience', 'Visa', 'Posted (IST)', 'Found (IST)', 'Why this score', 'Status', 'Notes', 'Open?', 'ID'];
var FIELDS = ['score', 'company', 'title', 'role', 'where', 'experience', 'visa', 'posted', 'found', 'why'];
var STATUS = 10, NOTES = 11, OPEN = 12, ID = 13;

// Run this once. It prepares the tab and prints the key to save in GitHub.
function setup() {
  var props = PropertiesService.getScriptProperties();
  props.setProperty('SHEET_ID', SpreadsheetApp.getActiveSpreadsheet().getId());
  if (!props.getProperty('KEY')) props.setProperty('KEY', Utilities.getUuid() + Utilities.getUuid());
  prepare_();
  console.log('SHEET_KEY: ' + props.getProperty('KEY'));
}

function prepare_() {
  var ss = SpreadsheetApp.openById(PropertiesService.getScriptProperties().getProperty('SHEET_ID'));
  var sh = ss.getSheetByName('Jobs');
  if (sh) return sh;
  sh = ss.insertSheet('Jobs', 0);
  if (sh.getMaxRows() < 3000) sh.insertRowsAfter(sh.getMaxRows(), 3000 - sh.getMaxRows());
  var rows = sh.getMaxRows();
  sh.getRange(1, 2, rows, HEAD.length - 1).setNumberFormat('@');
  sh.getRange(1, 1, 1, HEAD.length).setValues([HEAD]).setFontWeight('bold');
  sh.setFrozenRows(1);
  [55, 130, 330, 120, 150, 85, 100, 125, 125, 420, 95, 200, 60].forEach(function (w, i) { sh.setColumnWidth(i + 1, w); });
  sh.getRange(1, STATUS, rows, 1).setWrapStrategy(SpreadsheetApp.WrapStrategy.WRAP);
  sh.getRange(2, STATUS + 1, rows - 1, 1).setDataValidation(SpreadsheetApp.newDataValidation()
    .requireValueInList(['To apply', 'Applied', 'Interview', 'Offer', 'Rejected', 'Skip'], true).setAllowInvalid(true).build());
  sh.getRange(1, 1, rows, HEAD.length).createFilter();
  sh.hideColumns(ID + 1);
  return sh;
}

// New rows plus what you typed. Pure, so it can be tested outside Google.
function merge(old, incoming) {
  var mine = {}, seen = {};
  old.forEach(function (r) { if (r[ID]) mine[r[ID]] = r; });
  var out = incoming.map(function (j) {
    seen[j.key] = true;
    var was = mine[j.key];
    return { url: j.url, row: FIELDS.map(function (f) { return j[f]; }).concat([was ? was[STATUS] : '', was ? was[NOTES] : '', 'Yes', j.key]) };
  });
  old.forEach(function (r) {
    if (r[ID] && !seen[r[ID]] && (r[STATUS] || r[NOTES])) {
      var row = r.slice(0, HEAD.length);
      row[OPEN] = 'No';
      out.push({ url: null, row: row });
    }
  });
  return out;
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    var body = JSON.parse(e.postData.contents);
    var key = PropertiesService.getScriptProperties().getProperty('KEY');
    if (!key || body.key !== key) return reply_({ ok: false, error: 'wrong key' });
    if (!body.rows || !body.rows.length) return reply_({ ok: false, error: 'no rows sent, sheet left as it was' });
    lock.waitLock(30000);
    var sh = prepare_(), last = sh.getLastRow(), old = [], links = {};
    if (last > 1) {
      var range = sh.getRange(2, 1, last - 1, HEAD.length);
      old = range.getValues();
      sh.getRange(2, 3, last - 1, 1).getRichTextValues().forEach(function (r, i) { links[old[i][ID]] = r[0] && r[0].getLinkUrl(); });
    }
    var rows = merge(old, body.rows), n = rows.length;
    if (n + 1 > sh.getMaxRows()) sh.insertRowsAfter(sh.getMaxRows(), n + 1 - sh.getMaxRows());
    sh.getRange(2, 1, n, HEAD.length).setValues(rows.map(function (r) { return r.row; }));
    sh.getRange(2, 3, n, 1).setRichTextValues(rows.map(function (r) {
      var url = r.url || links[r.row[ID]], t = SpreadsheetApp.newRichTextValue().setText(String(r.row[2]));
      return [(url ? t.setLinkUrl(url) : t).build()];
    }));
    if (last > n + 1) sh.getRange(n + 2, 1, last - n - 1, HEAD.length).clearContent();
    return reply_({ ok: true, open: body.rows.length });
  } catch (err) {
    return reply_({ ok: false, error: String(err) });
  } finally {
    lock.releaseLock();
  }
}

function reply_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
