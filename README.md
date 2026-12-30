# Anime Release Calendar

**[Open the calendar](https://benheise.github.io/anime-calendar/)**

A self-contained web page that shows when new anime episodes release on Crunchyroll,
HIDIVE, Netflix, Hulu, Prime Video and Disney+ in North America, in the viewer's own
time zone. There is one page per calendar year
([2026](https://benheise.github.io/anime-calendar/anime-calendar-2026.html),
[2027](https://benheise.github.io/anime-calendar/anime-calendar-2027.html),
[2028](https://benheise.github.io/anime-calendar/anime-calendar-2028.html)), linked so they
read as one calendar. The main link always shows the current year. Next year's calendar is
started at the beginning of December, or sooner if something is announced for it.

Each `anime-calendar-<year>.html` is a finished page: a flat file with every release
embedded, no server and no external data. The files are published to GitHub Pages, and also
work opened locally or sent as an attachment.

## What the page does

- **Schedule.** A week grid in hour rows, so releases line up by time of day across the
  week, after Japanese TV listings. Today's column, a current-time line, dimmed releases
  that are already out, and a Next up strip with countdowns. On a phone it becomes a day
  picker with a single-day list.
- **Up next.** The next seven days in order, with what came out in the last 24 hours.
- **One calendar across years.** A year switch in the header keeps the view you are in.
  The week buttons run on from one year into the next, the week of New Year's is complete on
  both pages, and your filters, search, starred shows and settings come along. Search also
  finds titles on the neighbouring years' calendars.
- **All shows.** Every title grouped by status (airing now, starting soon, date not
  announced, finished), with episode progress and sorting.
- **Guide.** How to read the schedule, time zones and daylight saving time, labels,
  platforms, sources and update cadence.
- **Cover art.** Each release shows the show's cover behind it, from AniList. The overlay
  behind the text is measured per cover so white text keeps at least 4.5:1 contrast (WCAG AA);
  dark covers stay vivid, bright ones get more overlay. Posters also appear in Up next, All
  shows and the show sheet. Art can be turned off, and is off by default when the system asks
  for more contrast. If AniList can't be reached, slots fall back to the plain design.
- **Show sheet.** Upcoming episodes, watch link, MyAnimeList and AniList links, research
  notes, and an **Add to calendar** .ics download (RFC 5545).
- **Filters.** Platform chips, a starred **My list**, and search, shared by every view.
- **Settings.** Time zone (automatic or chosen) and 12- or 24-hour clock. Settings and
  My list are stored in the browser only.
- **Works without JavaScript.** Where scripts are blocked (iOS Quick Look, mail previews),
  the page shows a snapshot of the build week in Eastern Time, the full show directory
  and the guide.
- Deep links (`#show:devils-crest`, `#schedule:2026-12-21`), keyboard shortcuts
  (`/` to search, ← → to change week), and a print stylesheet for the week.

## How it's built

```
anime-calendar-data.xlsx ──► build_calendar.py ──► anime-calendar-2026.html
                                    ▲
                     calendar-template.html
```

The workbook is the source of record, one row per title. `build_calendar.py` validates
it, computes every release (date, exact instant, episode numbers, premiere and finale
flags), and embeds that list in the template. The page only renders: it converts each
instant to the viewer's time zone. All scheduling rules live in one place, the build.

| File | Role |
|---|---|
| `anime-calendar-data.xlsx` | Source of record, plus research-cooldown columns |
| `build_calendar.py` | Validates the workbook, computes releases, builds the page |
| `calendar-template.html` | Page template: styles, platform colours, rendering |
| `covers.py`, `covers.json` | Cover art: AniList matching and per-cover overlay measurement; the cached result the build embeds |
| `anime-calendar-data-<year>.xlsx` | Later years' workbooks. One workbook per calendar year; `anime-calendar-data.xlsx` is 2026 |
| `anime-calendar-<year>.html` | Built output, one per workbook (committed; CI checks each is current and publishes them to Pages) |
| `sources.py`, `routes.json` | Checks the calendar against AnimeSchedule, AniList and three news feeds; how AnimeSchedule's pages map to AniList IDs |
| `live.py` | Checks the published site: right pages, right year, working, not stale, covers loading |
| `tests/` | Unit tests for the schedule model, validation, rendering, covers and source checks |
| `verify.js` | Runs the built page in jsdom and checks views, routing, export and placements |
| `smoke.js` | Year-independent jsdom check run on every other year's page |
| `years.js` | Checks the links between consecutive years' pages |
| `CLAUDE.md` | Operating notes for research sweeps: source hierarchy, DST rules, past failures |

## Usage

Requires Python 3.9+ and Node 22.

```sh
make install       # pip install -r requirements.txt && npm ci
make check         # validate every year's workbook
make               # rebuild every anime-calendar-<year>.html
make test          # unit tests, validation, and the jsdom check (what CI runs)
```

Or call the script directly:

```sh
python3 build_calendar.py --check
python3 build_calendar.py --today 2026-11-06 --out /tmp/page.html   # reproducible build
python3 build_calendar.py --dump-airings "Devils' Crest"            # every computed release
python3 build_calendar.py --fetch-covers                            # match new rows on AniList, measure covers
python3 build_calendar.py --data anime-calendar-data-2027.xlsx      # build another year's page
python3 build_calendar.py --new-year 2028                           # start (or top up) 2028 from 2027, link both pages
```

## Checking the sources

```sh
python3 sources.py                       # everything: listings two weeks back and three ahead, news for 21 days
python3 sources.py --feeds --days 9      # the news feeds only
```

`sources.py` compares every workbook with [AnimeSchedule](https://animeschedule.net/)'s
timetables and [AniList](https://anilist.co/)'s airing schedules, and reads the Crunchyroll News,
What's on Netflix and What's on Disney Plus feeds. It lists wrong days, times, episode numbers
and endings, breaks, shows missing from the calendar, and news about shows on it. It only
reports: a person or a sweep decides what to change. It exits with status 2 when a source
could not be read, so a failure is never mistaken for "no differences".

Crunchyroll's feed holds only its newest 50 stories, so a daily workflow (`feeds.yml`) saves the
headlines to the [`news` branch](https://github.com/benheise/anime-calendar/tree/news).

Every Monday at 5:04 PM Eastern, `weekly.yml` runs `sources.py`, the tests and `live.py` on a
GitHub-hosted runner and saves the reports as an artifact. A scheduled review then reads them,
updates the calendar if something changed, and checks the live site again.

## Publishing

Every push to `main` runs CI (`.github/workflows/ci.yml`). When it passes, every committed
`anime-calendar-<year>.html` is deployed to GitHub Pages under its own name, and the current
year's page (US Eastern) also as `index.html`. A scheduled run on Jan 1 switches the main
link to the new year. Merging a data update is all it takes to publish it. The page computes "now" in the viewer's browser, so
it stays current between updates. A failing check blocks the deploy and leaves the last
good version live.

## Workbook columns

The required columns are listed in `REQUIRED_COLS` in `build_calendar.py`. The ones that
shape the schedule:

| Column | Meaning |
|---|---|
| `Schedule` | `Fri · Oct 2` premiere date, `Saturdays` open weekly slot, `Fall 2026` no date yet, `Released Jun 19` past one-off, `All at once · Nov 26` batch drop |
| `Time (ET)` | Release time as a US Eastern **summer** (EDT) reference; blank for time TBA |
| `US-anchored` | `yes` when the release is pinned to a US clock (Netflix midnight Pacific) instead of Japan's |
| `Episodes`, `Count confirmed` | Run length; without a count a run is assumed to be 12 episodes and the last is a likely finale |
| `Explicit end` | Last release date; overrides the count |
| `Skip dates`, `Extra dates`, `Double dates` | Break weeks, off-cadence airings, two-episode releases (ISO dates) |
| `First episode` | Starting number for the second half of a split season |
| `Carryover` | `yes` for a series continuing from an earlier season |
| `Also on` | A second supported platform carrying the same show |
| `AniList ID` | The show's AniList entry (`anilist.co/anime/<id>`), for cover art and links; `none` if it isn't on AniList |

## Contributing a correction

Release times change often. If a release doesn't match what you see on the platform,
open an issue with the title, platform, and the date and time you saw it. Observed
releases outrank every other source (see `CLAUDE.md` §6).

## License

MIT. An unofficial fan reference, not affiliated with any streaming service or studio.
