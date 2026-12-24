// Checks the links between the years' pages, in jsdom.
//
//   node years.js anime-calendar-2026.html anime-calendar-2027.html [...]
//
// Give it every year's page. Each pair of consecutive years is checked: the week of New
// Year's is the same on both, the week buttons run on from one page to the other, and the
// year switch, "Up next", search, My list and old links all lead to the right page. It reads
// the dates and titles it needs from the pages, so it doesn't change from year to year.
process.env.TZ = 'America/New_York';
const fs = require('fs');
const { JSDOM, VirtualConsole } = require('jsdom');

const files = process.argv.slice(2).sort();
let passes = 0, fails = 0;
const ok = (c, m) => { if (c) passes++; else { fails++; console.log('  FAIL:', m); } };
const text = el => (el ? el.textContent : '').replace(/\s+/g, ' ').trim();
const sleep = ms => new Promise(r => setTimeout(r, ms));
const SITE = 'https://calendar.test/';
const nameOf = y => `anime-calendar-${y}.html`;
const addDays = (k, n) => { const [y, m, d] = k.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10); };
const monday = k => addDays(k, -((new Date(k + 'T00:00:00Z').getUTCDay() + 6) % 7));

function load(file) {
  const html = fs.readFileSync(file, 'utf8');
  const data = JSON.parse(html.match(/const PAYLOAD = (\{.*\});\n/)[1]);
  return { file, html, data, year: data.year };
}
// Open a page at a moment (local ET), at an address. Navigations away land in `left`.
async function open(page, when, { hash = '', path = nameOf(page.year), store = {}, url } = {}) {
  const left = [], errors = [];
  const vc = new VirtualConsole();
  vc.on('jsdomError', e => { const m = String(e && e.message || e); if (!/Not implemented/.test(m)) errors.push(m); });
  const dom = new JSDOM(page.html, {
    url: url || SITE + path + hash, runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(win) {
      const Real = win.Date, fixed = new Real(when).getTime();
      class FakeDate extends Real {
        constructor(...a) { if (a.length === 0) super(fixed); else super(...a); }
        static now() { return fixed; }
      }
      win.Date = FakeDate;
      win.__arcLeave = u => left.push(u.replace(SITE, ''));
      if (!url) for (const [k, v] of Object.entries(store)) win.localStorage.setItem('arc.' + k, JSON.stringify(v));
    },
  });
  await sleep(40);
  const win = dom.window, doc = win.document;
  const $ = s => doc.querySelector(s), $$ = s => [...doc.querySelectorAll(s)];
  return { win, doc, $, $$, left, errors, click: async s => { (typeof s === 'string' ? $(s) : s).click(); await sleep(10); },
    go: async h => { win.location.hash = h; await sleep(30); },
    type: async q => { $('#q').value = q; $('#q').dispatchEvent(new win.Event('input')); await sleep(160); },
    week: () => $$('#week-wrap section.day').map(d => d.dataset.day + ' ' + [...d.querySelectorAll('.ep-btn')].map(e => e.getAttribute('aria-label')).join(' | ')) };
}

async function pair(older, newer) {
  const A = older.year, B = newer.year, last = monday(`${A}-12-31`), december = `${A}-12-10T10:00:00`;
  const onlyIn = (p, q) => p.data.shows.filter(s => !s.o && !q.data.shows.some(t => t.t === s.t));
  // A year that was just started may hold nothing but carried-over shows: then any will do.
  const oldOnly = onlyIn(older, newer)[0], newOnly = onlyIn(newer, older)[0];
  const starred = newOnly || newer.data.shows.find(s => !s.o);
  console.log(`${A} ↔ ${B}`);

  const a = await open(older, december, { hash: '#schedule:' + last, store: { plats: ['Crunchyroll'] } });
  await a.click('.chip[data-plat=""]');
  ok(text(a.$('.years [aria-current]')) === String(A), `the switch marks ${A} as the current page`);
  ok(a.$(`.years a[data-year="${B}"]`).href === SITE + nameOf(B) + '#schedule', `the switch leads to ${B}`);
  ok(!a.$('#wk-next').disabled && a.$('#wk-next').getAttribute('aria-label').includes(String(B)), `Next stays on in ${A}'s last week`);
  const weekA = a.week();
  ok(weekA.length === 7 && weekA.join('').includes('M'), 'the week of New Year\'s has releases');
  a.$('#q').value = 'left typed';
  await a.click('#wk-next');
  ok(a.left[0] === `${nameOf(B)}#schedule:${addDays(last, 7)}`, `Next opens the following week on ${B} (${a.left[0]})`);
  ok(JSON.parse(a.win.sessionStorage.getItem('arc.hop')).q === 'left typed', 'the search goes along');
  ok(a.win.location.hash === '#schedule:' + last, 'Back would return to the week that was left');

  const b = await open(newer, december, { hash: '#schedule:' + last });
  const spans = newer.data.win[0] <= last;
  if (spans) ok(JSON.stringify(b.week()) === JSON.stringify(weekA), 'the week of New Year\'s is the same on both pages');
  await b.click('#wk-prev');
  ok(b.left[0] === `${nameOf(A)}#schedule:${addDays(spans ? last : monday(newer.data.win[0]), -7)}`, `Previous opens the week before on ${A} (${b.left[0]})`);
  await b.click('#wk-today');
  ok(b.left[1] === nameOf(A) + '#schedule', `This week leads to ${A} in December`);
  ok(b.$('#tab-upcoming').href === SITE + nameOf(A) + '#upcoming', `Up next leads to ${A} in December`);
  await b.go('#upcoming');
  ok(text(b.$('#agenda')).includes(`on the ${A} calendar`), 'and says so if opened directly');
  ok(b.$(`.years a[data-year="${A}"]`).href.endsWith('#upcoming'), `from Up next the switch opens ${A}'s Up next`);

  // search and My list reach across
  await a.go('#shows');
  if (newOnly) {
    await a.type(newOnly.t.toLowerCase());
    const hit = a.$$('.xyear a.dir-link').find(x => text(x) === newOnly.t);
    ok(hit && hit.href === `${SITE}${nameOf(B)}#show:${newOnly.i}`, `search on ${A} finds "${newOnly.t}" on ${B}`);
  }
  const m = await open(newer, december, { hash: '#shows', store: { mine: [oldOnly.i] } });
  await m.click(`[data-star="${starred.i}"]`);
  ok(m.win.localStorage.getItem('arc.mine') === JSON.stringify([oldOnly.i, starred.i]), `starring on ${B} keeps ${A}'s stars`);
  await m.click('#mine-chip');
  ok(text(m.$('.xyear')).includes(oldOnly.t), `My list on ${B} also lists ${A}'s stars`);
  ok(m.$$('#dir-wrap .dir-row').length === 2, 'and nothing else');

  // the directory and the counts are this year's alone
  for (const [p, q] of [[a, older], [b, newer]]) {
    await p.go('#shows'); await p.type('');
    const own = q.data.shows.filter(s => !s.o).length;
    ok(p.$$('#dir-wrap .dir-row').length === own && Number(text(p.$('.tab-n'))) === own, `${q.year} lists its own ${own} titles`);
  }
  const guest = older.data.shows.find(s => s.o === B);
  if (guest) {
    await a.go('#show:' + guest.i);
    ok(text(a.$('.sh-year')).includes(`${B} calendar`), `a ${B} show opened on ${A} names its calendar`);
  }

  // old links and the main address
  const c = await open(newer, `${B}-02-10T10:00:00`, { path: '', hash: '#show:' + oldOnly.i });
  ok(c.left[0] === `${nameOf(A)}#show:${oldOnly.i}`, `a saved link to a show that ended in ${A} opens it there (${c.left[0]})`);
  const d = await open(newer, `${B}-02-10T10:00:00`, { path: '', hash: `#schedule:${A}-11-18` });
  ok(d.left[0] === `${nameOf(A)}#schedule:${monday(`${A}-11-18`)}`, `a saved link to a week of ${A} opens it there`);
  const e = await open(older, `${B}-01-01T09:00:00`, { path: '' });
  ok(e.left[0] === nameOf(B), `the main address moves on to ${B} on January 1 even before it is republished`);
  const f = await open(older, `${B}-02-10T10:00:00`);
  ok(!f.left.length && text(f.$('#sweep')).includes(`${A} calendar has ended`), `${A}'s own page stays put and points to ${B}`);
  const g = await open(newer, `${B}-01-01T09:00:00`, { path: '', hash: '#upcoming' });
  ok(!g.left.length && g.$$('#agenda li.ag').length > 0, `Up next works on ${B} from January 1`);

  // an embedded preview: no storage, no address to stay on
  const p = await open(older, december, { url: 'about:blank' });
  const link = p.$(`.years a[data-year="${B}"]`);
  ok(link.href.startsWith(older.data.site + nameOf(B)) && link.target === '_blank', 'in a preview the switch opens the published page in a new tab');
  while (text(p.$('#wk-range')) && !p.$('#wk-next').getAttribute('aria-label').includes(String(B))) await p.click('#wk-next');
  const before = text(p.$('#wk-range'));
  await p.click('#wk-next');
  ok(text(p.$('#wk-range')) === before && text(p.$('.toast')).includes(older.data.site + nameOf(B)), 'and Next past the last week gives its address');

  for (const [n, x] of Object.entries({ a, b, m, c, d, e, f, g, p })) { ok(!x.errors.length, `no script errors (${n}): ${x.errors.join(' | ')}`); x.win.close(); }
}

(async () => {
  const pages = files.map(load).sort((x, y) => x.year - y.year);
  if (pages.length < 2) console.log('only one year: nothing to link');
  for (let i = 1; i < pages.length; i++) await pair(pages[i - 1], pages[i]);
  console.log(`\n${passes} passed, ${fails} failed`);
  process.exit(fails ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
