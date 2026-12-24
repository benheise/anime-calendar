// Year-independent check of a built calendar page in jsdom.
//
//   node smoke.js <html> <YYYY-MM-DD> [first-week-range]
//
// verify.js asserts the current year's sweep placements. Every other year's page (the
// next year's, started early by --new-year) gets this instead: it loads, scripts run
// without errors, the no-JS snapshot and the directory are complete, each view opens,
// and the schedule opens on the expected week (a page built before its year starts
// opens on its first week).
process.env.TZ = 'America/New_York';
const fs = require('fs');
const { JSDOM, VirtualConsole } = require('jsdom');

const [file, todayIso, wantRange] = process.argv.slice(2);
if (!file || !todayIso) { console.error('usage: node smoke.js <html> <YYYY-MM-DD> [range]'); process.exit(2); }
const html = fs.readFileSync(file, 'utf8');
let fails = 0, passes = 0;
const ok = (c, m) => { if (c) passes++; else { fails++; console.log('  FAIL:', m); } };
const text = el => (el ? el.textContent : '').replace(/\s+/g, ' ').trim();
const sleep = ms => new Promise(r => setTimeout(r, ms));

{
  const d = new JSDOM(html).window.document;
  const rows = d.querySelectorAll('#dir-wrap li.dir-row');
  const count = Number(text(d.querySelector('.tab-n')));
  ok(d.querySelectorAll('#week-wrap section.day').length === 7, 'static week has 7 days');
  ok(rows.length === count && count > 0, `directory lists every title (${rows.length} of ${count})`);
  ok(!/<<[A-Z_]+>>/.test(html), 'no unfilled template placeholders');
  if (wantRange) ok(text(d.querySelector('#wk-range')) === wantRange || html.includes(wantRange),
    `static snapshot is the week ${wantRange}`);
}

const errors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', e => { const m = String(e && e.message || e); if (!/Not implemented/.test(m)) errors.push(m); });
const [Y, M, D] = todayIso.split('-').map(Number);
const dom = new JSDOM(html, {
  url: `https://calendar.test/${(html.match(/"year":(\d{4})/) || [])[1] ? `anime-calendar-${html.match(/"year":(\d{4})/)[1]}.html` : ''}`, runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc,
  beforeParse(win) {
    const Real = win.Date, fixed = new Real(Y, M - 1, D, 10, 0, 0).getTime();
    class FakeDate extends Real {
      constructor(...a) { if (a.length === 0) super(fixed); else super(...a); }
      static now() { return fixed; }
    }
    win.Date = FakeDate;
  },
});
const win = dom.window, doc = win.document, $ = s => doc.querySelector(s);

(async () => {
  await sleep(50);
  ok(errors.length === 0, 'no script errors: ' + errors.join(' | '));
  const range = text($('#wk-range'));
  console.log(`  ${file}: opens on ${range} — ${text($('#wk-meta'))}`);
  if (wantRange) ok(range === wantRange, `opens on ${wantRange} (got ${range})`);
  // A year whose workbook holds only undated titles (2028, started for one announcement)
  // has no releases to show yet; every other page must open on a week with releases.
  if ((win.PAYLOAD || {}).airs ? win.PAYLOAD.airs.length : /"airs":\[[^\]]/.test(html))
    ok(doc.querySelectorAll('#week-wrap li.ep').length > 0, 'the opening week has releases');
  else
    ok(text($('#unscheduled')).includes(doc.querySelector('#dir-wrap .dir-title') ? text(doc.querySelector('#dir-wrap .dir-title')) : ''),
      'undated-only year lists its titles as unscheduled');
  for (const view of ['#upcoming', '#shows', '#guide', '#schedule']) {
    win.location.hash = view; await sleep(30);
    ok(!$(view).hidden, `${view} view opens`);
  }
  ok(errors.length === 0, 'still no script errors after switching views: ' + errors.join(' | '));
  console.log(`\n${passes} passed, ${fails} failed`);
  process.exit(fails ? 1 : 0);
})();
