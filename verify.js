// End-to-end check of the built calendar in jsdom.
//
//   node verify.js [html] [YYYY-MM-DD]      (default: anime-calendar-2027.html, 2027-01-01)
//
// Runs the page with the clock pinned to 10:00 AM US Eastern on the given day, then checks:
//   1. the no-JS fallback (what iOS Quick Look shows): static week, directory, guide;
//   2. the scripted page: views, routing, filters, search, the show sheet, settings,
//      calendar (.ics) export;
//   3. specific placements that recent sweeps changed (weekday + displayed ET time).
//      Add an assertion here for every row a sweep changes — see CLAUDE.md §8.
process.env.TZ = 'America/New_York';            // the page reads the viewer's zone from Intl
const fs = require('fs');
const { JSDOM, VirtualConsole } = require('jsdom');

const file = process.argv[2] || 'anime-calendar-2027.html';
const todayIso = process.argv[3] || '2027-01-01';
const html = fs.readFileSync(file, 'utf8');

let fails = 0, passes = 0;
const ok = (cond, msg) => { if (cond) passes++; else { fails++; console.log('  FAIL:', msg); } };
const section = name => console.log(`\n${name}`);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const text = el => (el ? el.textContent : '').replace(/\s+/g, ' ').trim();

// ---------------------------------------------------------------- 1. no-JS fallback
section('static fallback (scripts off)');
{
  const { document: d } = new JSDOM(html).window;
  const days = d.querySelectorAll('#week-wrap section.day');
  const eps = d.querySelectorAll('#week-wrap li.ep');
  const rows = d.querySelectorAll('#dir-wrap li.dir-row');
  const count = Number(text(d.querySelector('.tab-n')));
  console.log(`  ${days.length} days, ${eps.length} releases, ${rows.length} directory rows`);
  ok(days.length === 7, 'static week has 7 days');
  ok(eps.length > 10, 'static week has releases (New Year week: most fall shows have ended)');
  ok(rows.length === count && count > 90, `directory lists every title (${rows.length} of ${count})`);
  ok(d.querySelector('#guide h2') && text(d.querySelector('#guide')).includes('Times and time zones'), 'guide is in the page');
  ok(!/Summer 2026 Anime Guide|How to read this<\/h/.test(html), 'old title and footer heading are gone');
  ok(/<title>Anime Release Calendar · /.test(html), 'page title names the calendar');
  ok(!/<<[A-Z_]+>>/.test(html), 'no unfilled template placeholders');
  // every static entry links to an existing directory row
  const ids = new Set([...rows].map(r => r.id));
  const dangling = [...d.querySelectorAll('#week-wrap a.ep-btn[href^="#"]')].filter(a => !ids.has(a.getAttribute('href').slice(1)));
  ok(dangling.length === 0, `static entries link to directory rows (${dangling.length} dangling)`);
  const staticArt = d.querySelectorAll('#week-wrap li.ep.has-art img.ep-art');
  ok(staticArt.length > 8, `static snapshot carries cover art (${staticArt.length} slots)`);
}

// ---------------------------------------------------------------- 2. scripted page
const errors = [];
const vc = new VirtualConsole();
vc.on('jsdomError', e => { const m = String(e && e.message || e); if (!/Not implemented/.test(m)) errors.push(m); });
vc.on('error', e => errors.push(String(e)));
const [Y, M, D] = todayIso.split('-').map(Number);
const dom = new JSDOM(html, {
  url: 'https://calendar.test/', runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc,
  beforeParse(win) {
    const Real = win.Date, fixed = new Real(Y, M - 1, D, 10, 0, 0).getTime();
    class FakeDate extends Real {
      constructor(...a) { if (a.length === 0) super(fixed); else super(...a); }
      static now() { return fixed; }
    }
    win.Date = FakeDate;
  },
});
const win = dom.window, doc = win.document;
const $ = s => doc.querySelector(s), $$ = s => [...doc.querySelectorAll(s)];
const go = async hash => { win.location.hash = hash; await sleep(30); };
const isOpen = d => !!(d && (d.open || d.hasAttribute('open')));
const click = async sel => { const el = typeof sel === 'string' ? $(sel) : sel; el.click(); await sleep(10); };

// Week as {Mon: [{time, title, meta}], ...}
function week() {
  const out = { _range: text($('#wk-range')), _meta: text($('#wk-meta')) };
  $$('#week-wrap section.day').forEach(sec => {
    out[text(sec.querySelector('.day-name'))] = [...sec.querySelectorAll('li.ep')].map(li => ({
      time: text(li.querySelector('.ep-time')), title: text(li.querySelector('.ep-title')),
      meta: text(li.querySelector('.ep-meta')), past: li.classList.contains('is-past'),
    }));
  });
  return out;
}
const find = (day, title) => (day || []).find(e => e.title.includes(title));
const has = (day, title, time) => { const e = find(day, title); return !!e && (!time || e.time === time); };
const anywhere = (w, title) => Object.keys(w).some(k => Array.isArray(w[k]) && find(w[k], title));

(async () => {
  section('scripted page');
  ok(doc.documentElement.classList.contains('js'), 'html.js class set');
  ok(errors.length === 0, 'no script errors: ' + errors.join(' | '));
  ok(text($('#tz-label')) === 'EST', `time zone label reads EST (got ${text($('#tz-label'))})`);
  ok($$('#filters .chip[data-plat]').length === 1 + JSON.parse(html.match(/"platforms":(\[[^\]]*\])/)[1]).length, 'one chip per platform plus All');

  // ---- this week (clock pinned to Fri Jan 1, 10:00 AM ET)
  section(`this week`);
  let w = week();
  const ep = (day, title, n) => { const e = find(day, title); return !!e && new RegExp(`Ep ${n}(?![\\d–])`).test(e.meta); };
  const tag = (day, title, re) => { const e = find(day, title); return !!e && re.test(e.meta); };
  console.log(`  ${w._range} — ${w._meta}`);
  ok(w._range === 'Dec 28 – Jan 3, 2027', `opens on the current week (got ${w._range})`);
  ok($('section.day.is-today') && $('section.day.is-today').dataset.day === todayIso, 'today column highlighted');
  ok($('#week-wrap .nowline'), 'now line drawn in today\'s column');
  ok(find(w.Fri, 'The Final-Boss Prince').past, 'releases before now are dimmed');
  ok(!find(w.Fri, 'Rilakkuma').past, 'releases after now are not dimmed');
  ok(!$('#nextup').hidden, 'Next up strip shown on the current week');
  // The New Year week is the same on both pages: Dec 28–31 comes from the 2026 workbook
  ok(has(w.Mon, 'Psyren', '9:30 AM') && ep(w.Mon, 'Psyren', 10) && tag(w.Mon, 'Psyren', /finale/i), 'Psyren ends Mon Dec 28, Ep 10 (2026 workbook)');
  ok(has(w.Wed, 'Star Gate', '9:00 PM') && ep(w.Wed, 'Star Gate', '1–2') && tag(w.Wed, 'Star Gate', /Premiere/), 'Star Gate premieres Wed Dec 30, 9:00 PM, Ep 1–2 (seen by Ben)');
  ok(has(w.Thu, 'The Fledgling Demon Lord', '9:30 AM') && tag(w.Thu, 'The Fledgling Demon Lord', /Premiere/), 'Fledgling Demon Lord premieres Thu Dec 31, 9:30 AM (seen by Ben)');
  ok(ep(w.Tue, 'Battle Spirits', 12) && tag(w.Tue, 'Battle Spirits', /finale/i), 'Battle Spirits ends Tue Dec 29, Ep 12 (2026 workbook)');
  ok(has(w.Thu, 'Wazamonogatari Karen Ogre', '8:30 AM') && tag(w.Thu, 'Wazamonogatari Karen Ogre', /All 2 episodes/), 'MONOGATARI special Thu Dec 31, 8:30 AM, both parts');
  // Jan 1–3, from the 2027 workbook
  ok(has(w.Fri, 'The Final-Boss Prince', '9:30 AM') && tag(w.Fri, 'The Final-Boss Prince', /Premiere/), 'The Final-Boss Prince premieres Fri Jan 1, 9:30 AM (seen by Ben)');
  ok(has(w.Fri, "Devils' Crest", '7:00 AM') && ep(w.Fri, "Devils' Crest", 10), "Devils' Crest Fri Jan 1, 7:00 AM, Ep 10");
  ok(has(w.Fri, 'Rilakkuma', '8:00 PM'), 'Rilakkuma Fri 8:00 PM (aired subs, not the lineup\'s 9:00)');
  ok(!has(w.Sat, 'Case Closed') && !has(w.Sat, 'Star Detective Precure!') && !has(w.Sat, 'Marronnier'), 'Case Closed, Precure and Marronnier off Sat Jan 2 (New Year break)');
  ok(has(w.Sat, 'Huo Wang', '5:00 AM') && ep(w.Sat, 'Huo Wang', 5), 'Huo Wang Sat Jan 2, 5:00 AM, Ep 5');
  ok(has(w.Sat, 'The Cat and the Dragon Season 2', 'Time TBA') && tag(w.Sat, 'The Cat and the Dragon', /Premiere/), 'The Cat and the Dragon S2 premieres Sat Jan 2, time TBA');
  ok(has(w.Sun, 'Red Riding Hood') && tag(w.Sun, 'Red Riding Hood', /Premiere/) && !tag(w.Sun, 'Red Riding Hood', /Film/), 'Red Riding Hood premieres Sun Jan 3, a series, not a film');
  ok(has(w.Sun, 'From Far Away', '11:00 AM') && ep(w.Sun, 'From Far Away', 13), 'From Far Away cour 2 Sun Jan 3, 11:00 AM, Ep 13');
  ok(!has(w.Sun, 'Dragon Ball Super: Beerus'), 'DBS Beerus off Sun Jan 3 (New Year break)');
  ok(!has(w.Sat, 'Black Clover') && !has(w.Sun, 'Aoashi'), 'Black Clover and Aoashi, finished in 2026, stay off Jan 2–3');
  ok(!has(w.Tue, 'Nia Liston') && !has(w.Tue, 'Suikoden') && !has(w.Wed, 'Magic Knight Rayearth'), 'Nia Liston, Suikoden and Rayearth off in the New Year week');

  // ---- next week (Jan 4 – 10)
  section('other weeks');
  await click('#wk-next'); w = week();
  console.log(`  ${w._range} — ${w._meta}`);
  ok(w._range === 'Jan 4 – 10, 2027', 'next button moves a week');
  ok($('#nextup').hidden, 'Next up strip only on the current week');
  ok(has(w.Tue, 'Nia Liston', '7:55 AM') && ep(w.Tue, 'Nia Liston', 13), 'Nia Liston cour 2 Tue Jan 5, 7:55 AM, Ep 13');
  ok(has(w.Tue, 'Suikoden: The Anime', '9:30 AM') && ep(w.Tue, 'Suikoden', 13), 'Suikoden cour 2 Tue Jan 5, 9:30 AM, Ep 13');
  ok(has(w.Wed, 'Magic Knight Rayearth', '10:15 AM') && ep(w.Wed, 'Magic Knight Rayearth', 11), 'Rayearth cour 2 Wed Jan 6, Ep 11');
  ok(has(w.Wed, 'Star Gate', '9:00 PM') && ep(w.Wed, 'Star Gate', '3–4'), 'Star Gate Wed Jan 6, Ep 3–4');
  ok(has(w.Mon, 'Magical Buffs', 'Time TBA') && ep(w.Mon, 'Magical Buffs', '1–2'), 'Magical Buffs two-episode premiere Mon Jan 4');
  ok(has(w.Fri, 'Sgt. Frog', '8:00 PM') && ep(w.Fri, 'Sgt. Frog', 13) && tag(w.Fri, 'Sgt. Frog', /Returns/), 'Sgt. Frog cour 2 Fri Jan 8, 8:00 PM, Ep 13');
  ok(has(w.Fri, 'Spirit Circle', 'Time TBA') && ep(w.Fri, 'Spirit Circle', 8), 'Spirit Circle weekly from Fri Jan 8, Ep 8, time TBA (AnimeSchedule has only a projection)');
  ok(has(w.Fri, 'HISTORIĒ') && ep(w.Fri, 'HISTORIĒ', '1–2'), 'HISTORIĒ HIDIVE Fri Jan 8, Ep 1–2');
  ok(has(w.Sat, 'Case Closed', '7:30 AM') && has(w.Sat, 'Marronnier', '10:00 AM') && ep(w.Sat, 'Marronnier', 13), 'Case Closed and Marronnier back Sat Jan 9');
  ok(!/Ep \d/.test(find(w.Sat, 'Case Closed').meta), 'Case Closed is an unnumbered carryover');
  ok(has(w.Sat, 'YAIBA', '5:00 AM') && ep(w.Sat, 'YAIBA', 25), 'YAIBA S2 Hulu Sat Jan 9, 5:00 AM, Ep 25');
  ok(has(w.Sat, 'MURCIÉLAGO', '9:00 AM') && has(w.Sat, 'Hirayasumi', '11:15 AM'), 'MURCIÉLAGO 9:00 AM and Hirayasumi 11:15 AM Sat Jan 9');
  ok(has(w.Sun, 'Shangri-La Frontier Season 3', 'Time TBA') && tag(w.Sun, 'Shangri-La', /Premiere/), 'Shangri-La Frontier S3 premieres Sun Jan 10 (lineup; AniList\'s Jan 17 not followed)');
  ok(has(w.Sun, 'Dragon Ball Super: Beerus', '11:00 AM') && ep(w.Sun, 'Beerus', 13), 'DBS Beerus back Sun Jan 10, Ep 13');
  await go('#schedule:2027-01-11'); w = week();
  console.log(`  ${w._range} — ${w._meta}`);
  ok(w._range === 'Jan 11 – 17, 2027', 'hash route #schedule:YYYY-MM-DD opens that week');
  ok(has(w.Mon, 'Giant Ojosama', '12:00 PM') && tag(w.Mon, 'Giant Ojosama', /Premiere/), 'Giant Ojosama premieres Mon Jan 11, 12:00 PM');
  ok(has(w.Fri, 'Lord of Mysteries Season 2') && ep(w.Fri, 'Lord of Mysteries', '1–2'), 'Lord of Mysteries S2 Fri Jan 15, Ep 1–2');
  await go('#schedule:2027-01-25'); w = week();
  ok(has(w.Wed, 'Star Gate', '9:00 PM') && ep(w.Wed, 'Star Gate', '9–10'), 'Star Gate Wed Jan 27, Ep 9–10');
  await go('#schedule:2027-02-01'); w = week();
  ok(!has(w.Wed, 'Star Gate'), 'Star Gate off Wed Feb 3 (Lunar New Year break)');
  // DST starts Sun Mar 14: rows that follow Japan or China move an hour later; US-anchored rows hold
  await go('#schedule:2027-03-08'); w = week();
  ok(has(w.Sat, 'Case Closed', '7:30 AM') && has(w.Fri, "Devils' Crest", '7:00 AM') && has(w.Tue, 'Nia Liston', '7:55 AM'), 'week of Mar 8 (EST): Case Closed 7:30, Devils\' Crest 7:00, Nia Liston 7:55');
  ok(has(w.Wed, 'Star Gate', '9:00 PM') && ep(w.Wed, 'Star Gate', '13–14'), 'Star Gate Wed Mar 10, 9:00 PM, Ep 13–14');
  await go('#schedule:2027-03-15'); w = week();
  ok(has(w.Sat, 'Case Closed', '7:30 AM'), 'Case Closed holds 7:30 AM after DST (US-anchored)');
  ok(has(w.Fri, "Devils' Crest", '8:00 AM') && has(w.Tue, 'Nia Liston', '8:55 AM'), 'Devils\' Crest 8:00 AM and Nia Liston 8:55 AM after DST (follow Japan)');
  ok(has(w.Wed, 'Star Gate', '10:00 PM') && ep(w.Wed, 'Star Gate', 15), 'Star Gate Wed Mar 17, 10:00 PM, Ep 15 (follows China)');
  await go('#schedule:2027-03-22'); w = week();
  ok(has(w.Sun, 'Psyren') && ep(w.Sun, 'Psyren', '11–13'), 'Psyren Eps 11–13 together Sun Mar 28');
  ok(!$('#sweep').hidden && text($('#sweep')).includes('Spring 2027'), 'sweep reminder in the week of Mar 22');
  // Jan 1 sweep: announced for later in the year, undated until a platform dates them
  const unsched = text($('#unscheduled'));
  ok(unsched.includes('Laid-Back Camp Season 4'), 'Laid-Back Camp Season 4 (new, April 2027) listed as undated');
  ok(unsched.includes("Everyone's Darling Has a Secret"), "Everyone's Darling Has a Secret (new, April 2027) listed as undated");
  ok(unsched.includes('Mushoku Tensei: Jobless Reincarnation Season 3'), 'Mushoku Tensei S3 cour 2 (new, July 2027) listed as undated');
  await go('#schedule'); await click('#wk-today');

  // ---- filters and search
  section('filters and search');
  await go('#schedule:2027-01-04');
  await click('#filters .chip[data-plat="Netflix"]');
  w = week();
  const all = Object.keys(w).filter(k => Array.isArray(w[k])).flatMap(k => w[k]);
  ok(all.length > 0 && all.every(e => /Netflix/.test(e.meta) || ['Daemons of the Shadow Realm', 'One Piece'].some(t => e.title.includes(t))), 'Netflix filter keeps only Netflix releases (and shows also on Netflix)');
  ok(text($('#wk-meta')).startsWith(`${all.length} release`), 'release count follows the filter');
  ok($('#clear-filters'), 'Clear filters appears when a filter is on');
  await click('#clear-filters');
  ok(!$('#clear-filters') && week().Fri.length > 5, 'Clear filters restores everything');
  await go('#shows');
  const q = $('#q'); q.value = 'devils'; q.dispatchEvent(new win.Event('input')); await sleep(200);
  let rows = $$('#dir-wrap li.dir-row');
  ok(rows.length === 1 && text(rows[0].querySelector('.dir-title')) === "Devils' Crest", 'search finds Devils\' Crest');
  q.value = ''; q.dispatchEvent(new win.Event('input')); await sleep(200);

  // ---- all shows
  section('all shows');
  rows = $$('#dir-wrap li.dir-row');
  ok(rows.length === Number(text($('.tab-n'))), 'directory lists every title');
  const groups = $$('#dir-wrap .dir-group').map(g => g.dataset.status);
  ok(groups.join() === 'airing,upcoming,tba', `status groups in order (${groups.join()})`);
  ok(text($('.dir-group[data-status="airing"]')).includes('Spirit Circle'), 'Spirit Circle under Airing (premiered Dec 27)');
  ok(text($('.dir-group[data-status="upcoming"]')).includes('Shangri-La Frontier Season 3'), 'Shangri-La Frontier S3 under Upcoming');
  ok(!/ · /.test(text($('#dir-wrap'))), 'no middle-dot joined meta strings in the directory');
  await click('#status-seg button[data-status="upcoming"]');
  ok($$('#dir-wrap .dir-group').length === 1, 'status filter shows one group');
  await click('#status-seg button[data-status="all"]');
  await click('.dir-row .star');
  ok(win.__arc.state.mine.size === 1 && text($('#mine-chip .n')) === '1', 'starring a show adds it to My list');
  await click('#mine-chip');
  ok($$('#dir-wrap li.dir-row').length === 1, 'My list filter shows only starred shows');
  ok(!$('#export-mine').hidden, 'Export my list appears once something is starred');
  await click('#mine-chip'); await click('.dir-row .star[aria-pressed="true"]');
  ok(win.__arc.state.mine.size === 0, 'unstarring removes it');
  let saved = null; try { saved = win.localStorage.getItem('arc.mine'); } catch (e) { /* ignore */ }
  ok(saved === '[]', 'My list persisted to localStorage');

  // ---- up next
  section('up next');
  await go('#upcoming');
  ok(!$('#upcoming').hidden && $('#schedule').hidden, 'Up next view shown, schedule hidden');
  const heads = $$('#agenda .agenda-h').map(text);
  ok(heads[0] === 'Out in the last 24 hours' && heads[1].startsWith('Today'), `agenda starts with recent, then Today (${heads.slice(0, 2).join(' / ')})`);
  ok(text($$('#agenda .agenda-day')[1].querySelector('.ag-title')).startsWith('Rilakkuma'), 'first upcoming release is Rilakkuma (8:00 PM)');
  ok(text($('#agenda .agenda-day')).includes('The Final-Boss Prince'), 'The Final-Boss Prince under Out in the last 24 hours');
  ok(text($$('#agenda .agenda-day')[1].querySelector('.ag-cd')) === 'in 10 h', 'countdown reads in 10 h');

  // ---- show sheet
  section('show sheet');
  await go('#show:devils-crest');
  const dlg = $('#detail');
  ok(dlg.open || dlg.hasAttribute('open'), 'deep link #show:id opens the sheet');
  ok(text($('#sh-title')) === "Devils' Crest", 'sheet title');
  const relRows = $$('#detail .rel li').map(text);
  ok(relRows[0] && relRows[0].startsWith('Fri Jan 8, 7:00 AM') && relRows[0].endsWith('Ep 11'), `next release row (${relRows[0]})`);
  ok($('#detail a.btn-primary') && /amazon\.com\/s\?k=Devils/.test($('#detail a.btn-primary').href), 'Watch on Prime Video links to a search');
  ok(/Prime exclusive/.test(text($('.sh-status'))), 'note shown under the title');
  ok(!/ · /.test(text($('#detail .facts'))), 'facts list has no middle-dot strings');
  await click('#detail [data-close]');
  ok(!(dlg.open || dlg.hasAttribute('open')) && !win.location.hash.startsWith('#show:'), 'closing clears the show hash');

  // ---- calendar export
  section('calendar export');
  const ics = win.__arc.buildIcs(['devils-crest']);
  const lines = ics.text.split('\r\n');
  const bytes = s => Buffer.byteLength(s, 'utf8');
  ok(ics.text.startsWith('BEGIN:VCALENDAR\r\nVERSION:2.0\r\n') && ics.text.endsWith('END:VCALENDAR\r\n'), 'VCALENDAR wrapper with CRLF');
  ok(!/[^\r]\n/.test(ics.text), 'every line ends in CRLF');
  ok(lines.every(l => bytes(l) <= 75), 'no physical line longer than 75 octets');
  ok(ics.count > 10, `the rest of Devils' Crest is exported, past the old 12-episode guess (got ${ics.count})`);
  ok(ics.text.includes('DTSTART:20270319T120000Z'), 'and stays at 21:00 JST after US clocks change: Mar 19, 8:00 AM EDT = 12:00Z');
  ok(ics.text.includes('DTSTART:20270108T120000Z') && ics.text.includes('SUMMARY:Devils\' Crest (Ep 11)'), 'Jan 8 7:00 AM EST = 12:00Z, Ep 11');
  const uids = ics.text.match(/^UID:.*$/gm);
  ok(uids.length === new Set(uids).size, 'UIDs are unique');
  ok(/^DTSTAMP:\d{8}T\d{6}Z$/m.test(ics.text) && /PRODID:/.test(ics.text), 'DTSTAMP and PRODID present');
  const long = 'SUMMARY:' + '★ Ultra-long title with commas, semicolons; and stars '.repeat(4);
  const folded = win.__arc.icsFold(long);
  ok(folded.split('\r\n').every(l => bytes(l) <= 75) && folded.replace(/\r\n /g, '') === long, 'folding keeps UTF-8 intact and unfolds to the original');
  const tba = win.__arc.buildIcs(['shangri-la-frontier-season-3']);
  ok(tba.count > 0 && /DTSTART;VALUE=DATE:20270110/.test(tba.text), 'time-TBA releases export as all-day events');

  // ---- settings: time zone and clock
  section('settings');
  await go('#schedule:2026-12-28');
  await click('#tz-btn');
  const sel = $('#tz-select');
  sel.value = 'Asia/Tokyo'; sel.dispatchEvent(new win.Event('change')); await sleep(10);
  w = week();
  ok(has(w.Sat, 'Huo Wang', '7:00 PM'), 'in Tokyo, Huo Wang moves to Sat 7:00 PM');
  ok(has(w.Fri, "Devils' Crest", '9:00 PM'), "in Tokyo, Devils' Crest is Fri 9:00 PM");
  ok(text($('#tz-label')) !== 'EST', 'time zone label follows the setting');
  const h24 = $('input[name="clock"][value="24"]'); h24.checked = true; h24.dispatchEvent(new win.Event('change')); await sleep(10);
  ok(has(week().Sat, 'Huo Wang', '19:00'), '24-hour clock');
  sel.value = 'auto'; sel.dispatchEvent(new win.Event('change'));
  const h12 = $('input[name="clock"][value="12"]'); h12.checked = true; h12.dispatchEvent(new win.Event('change')); await sleep(10);
  ok(has(week().Fri, "Devils' Crest", '7:00 AM'), 'back to automatic Eastern time');

  // ---- guide
  section('guide');
  await go('#guide');
  ok(!$('#guide').hidden && $('#filters').parentElement.hidden, 'guide shown without the filter bar');
  await go('#g-time');
  ok(!$('#guide').hidden, 'contents links open the guide');

  // ---- cover art
  section('cover art');
  await go('#schedule:2027-01-04');
  const artSlots = $$('#week-wrap li.ep.has-art');
  ok(artSlots.length > 40, `most slots carry cover art (${artSlots.length})`);
  ok(artSlots.every(li => /--scrim:0\.\d+/.test(li.getAttribute('style'))), 'every art slot carries its measured overlay strength');
  ok(artSlots.every(li => { const im = li.querySelector('img.ep-art'); return im && im.getAttribute('alt') === '' && im.getAttribute('referrerpolicy') === 'no-referrer' && im.getAttribute('loading') === 'lazy'; }),
     'art images are decorative, lazy, and send no referrer');
  const scrims = artSlots.map(li => Number(li.getAttribute('style').match(/--scrim:([\d.]+)/)[1]));
  ok(scrims.every(v => v >= 0.4 && v <= 0.85), `overlays within 0.40–0.85 (${Math.min(...scrims)}–${Math.max(...scrims)})`);
  const victim = artSlots.find(li => text(li.querySelector('.ep-title')) === 'Suikoden: The Anime');
  victim.querySelector('img.ep-art').dispatchEvent(new win.Event('error'));
  ok(!victim.classList.contains('has-art') && !victim.querySelector('img'), 'an image that fails to load falls back to the plain slot');
  await click('#wk-next'); await click('#wk-prev');
  const again = $$('#week-wrap li.ep').find(li => text(li.querySelector('.ep-title')) === 'Suikoden: The Anime');
  ok(again && !again.classList.contains('has-art'), 'a failed image is not retried on re-render');
  await click('#tz-btn');
  const artToggle = $('#art-toggle');
  ok(artToggle.checked, 'cover art is on by default');
  artToggle.checked = false; artToggle.dispatchEvent(new win.Event('change')); await sleep(10);
  ok(doc.documentElement.classList.contains('no-art'), 'turning art off switches the page to plain slots');
  artToggle.checked = true; artToggle.dispatchEvent(new win.Event('change')); await sleep(10);
  ok(!doc.documentElement.classList.contains('no-art'), 'and back on');
  await go('#show:devils-crest');
  ok($('#detail .sh-hero .thumb.lg img'), 'show sheet leads with the cover');
  const al = [...doc.querySelectorAll('#detail .links a')].find(a => text(a) === 'AniList');
  ok(al && /^https:\/\/anilist\.co\/anime\/\d+$/.test(al.href), `AniList link goes straight to the show (${al && al.href})`);
  await click('#detail [data-close]');
  await go('#upcoming');
  ok($$('#agenda .ag .thumb img').length > 5, 'Up next rows show poster thumbnails');
  await go('#shows');
  ok($$('#dir-wrap .dir-row .thumb img').length > 80, 'All shows rows show poster thumbnails');
  await go('#guide');
  ok(/AniList/.test(text($('#guide'))), 'Guide credits AniList for cover art');

  // ---- embedded previews (file viewers, mail apps)
  // Inside an iframe built from the file's contents, a bare "#view" link resolves against
  // the HOST page and navigates the preview away, and history.pushState throws. So every
  // in-page link must be handled in script (default prevented), views must switch without
  // waiting for hashchange, and nothing may depend on the URL actually changing.
  section('embedded preview safety');
  await go('#schedule');
  const cancelled = el => { const ev = new win.MouseEvent('click', { bubbles: true, cancelable: true, button: 0 }); el.dispatchEvent(ev); return ev.defaultPrevented; };
  const linkKinds = {
    'tab': '#tab-shows', 'brand': '.brand', 'footer link': '.foot a[href="#guide"]', 'skip link': '.skip',
    'schedule entry': '#week-wrap a.ep-btn', 'Next up card': '#nextup a.nu', 'guide contents': '.toc a',
  };
  for (const [kind, sel] of Object.entries(linkKinds)) {
    const el = $(sel);
    ok(el && cancelled(el), `${kind} click is handled in script, not by the browser`);
    if (isOpen($('#detail'))) await click('#detail [data-close]');
    await go('#schedule');
  }
  $('#tab-upcoming').click();
  ok(!$('#upcoming').hidden && $('#schedule').hidden, 'a tab switches views immediately, without waiting for hashchange');
  $('#tab-schedule').click();
  const realPush = win.history.pushState, realReplace = win.history.replaceState;
  win.history.pushState = win.history.replaceState = () => { throw new win.DOMException('Blocked in sandboxed preview', 'SecurityError'); };
  const errsBefore = errors.length;
  $('#tab-guide').click();
  ok(!$('#guide').hidden, 'tabs still work when the browser refuses URL changes');
  $('#tab-shows').click();
  $('#dir-wrap a.dir-link').click();
  ok(isOpen($('#detail')) && !$('#shows').hidden, 'show sheet still opens when the browser refuses URL changes');
  $('#detail [data-close]').click();
  ok(!isOpen($('#detail')), 'and closes');
  ok(errors.length === errsBefore, 'no errors when history changes are refused');
  win.history.pushState = realPush; win.history.replaceState = realReplace;
  $('#tab-schedule').click();

  ok(errors.length === 0, 'no script errors after interaction: ' + errors.join(' | '));
  console.log(`\n${passes} passed, ${fails} failed`);
  win.close();
  process.exit(fails ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
