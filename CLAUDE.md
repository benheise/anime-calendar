# Anime Calendar — operating notes

Working rules for the anime release calendar. One workbook per calendar year
(`anime-calendar-data.xlsx` is 2026, `anime-calendar-data-2027.xlsx` and later), each built
by `build_calendar.py` into `anime-calendar-<year>.html` (§7, "One workbook per year"). Every rule here was written after a
specific failure that Ben caught, not from theory. Read this before any sweep.

---

## 0. The one-line summary

**Almost every error in this project came from treating one source's silence or one
source's number as the whole truth.** Absence of a listing is not absence of the thing.
A broadcast time is not a stream time. A lineup post is not the final lineup.

---

## Start every sweep with `sources.py` (Ben, Dec 30)

```
python3 sources.py                  # AnimeSchedule, AniList and the three news feeds, against every workbook
python3 sources.py --feeds --days 9 # the feeds only: the weekly check
```
Until Dec 30 every sweep wrote its own throwaway code to diff the calendar against
AnimeSchedule and AniList, and built the title map by hand. It is now one tested script. **Run
it, don't rewrite it.** If it misses something, fix it there and add a test.

- It **reports only**. Its findings are leads; the rules below still decide what to change. It
  marks which differences rest on aired episodes and which on projections (§1), and which rows
  hold a time Ben observed.
- Work through every section of the output. "None" is a result; **"NOT FULLY READ" or "NOT
  COVERED" is not.** Check that source or those dates by hand and say so in the report.
- `routes.json` maps AnimeSchedule's page names to AniList IDs, which is how shows are matched.
  The script adds new ones; commit it. To record a decision, add `"skip": "why"` (on a
  supported platform's list, but not available here) or `"row": "Calendar title"` (force a
  match) to the entry.
- It can't see HIDIVE's or Prime Video's announcements, or the Anime UK News thread. Search
  those by hand every sweep (§3, §4).

**The Crunchyroll feed forgets.** It holds its newest 50 stories: 7 days in a quiet week, about
4 in a busy one, and it can't be paged back. Sweeps are two weeks apart, so most stories were
gone before anyone looked. `.github/workflows/feeds.yml` now saves it every day to
`crunchyroll.json` on the `news` branch (headlines and links, 120 days), and `sources.py` reads
the feed and the archive together. If it says the daily save has stopped, look at that workflow.
What's on Netflix and What's on Disney Plus page back, so they need no archive.

### The weekly check: GitHub gathers, Claude reviews, then QA (Ben, Dec 30)

1. **Mondays, 5:04 PM ET:** `.github/workflows/weekly.yml` runs on a free GitHub runner. It runs
   `sources.py` for nine days, `make test`, and `live.py` on the published site, and saves
   everything as one artifact, `weekly-check` (`sources.txt`, `tests.txt`, `live.txt`,
   `status.txt`, `routes.json`; kept 30 days).
2. **5:31 PM ET:** the weekly review task reads those reports, applies what they settle, and
   publishes. GitHub starts scheduled jobs late, so if today's run isn't there the task starts it
   (`workflow_dispatch`) and waits. The two never depend on the clock being right.
3. **QA, after publishing:** `python3 live.py`, plus a second look at each changed row against its
   source.

The job turns red when a test or the live site fails, so a problem still shows on GitHub in a
week when the review can't run. A source that couldn't be fully read doesn't turn it red; it is
in `sources.txt`, and the review handles it.

---

## 1. Source hierarchy

For each fact, prefer in this order. Do not stop at the first source that answers.

| Fact | Best source | Known trap |
|---|---|---|
| Streaming time | **AnimeSchedule** seasonal/per-show (sub time) | **LiveChart publishes the JAPANESE BROADCAST time**, not the stream |
| Streaming time, non-CR | The platform's own lineup post | AnimeSchedule tracks CR sub times best |
| Premiere date | The platform's own lineup announcement | Aggregator dates can be the JST date, a day off |
| Episode count | ANN / Wikipedia episode list | "Expected to have N" ≠ confirmed |
| Whether it ended | Wikipedia episode list, LiveChart status | Carryover rows run forever if unchecked |
| Day of week | Compute it from the date yourself | AnimeSchedule's weekday labels are often wrong |

**Verify any day-of-week claim by computing it from the date.** AnimeSchedule has labelled
Oct 2 as "Thu" and Oct 7 as "Tue". The dates were right, the labels were not.

**AnimeSchedule is best for times, not for dates.** When it and the platform disagree on a
DATE, the platform wins; when they disagree on a TIME, AnimeSchedule wins. Record the
conflict in `Caveat`, set a 7-day interval, and let the air date settle it.

### Do not overturn AnimeSchedule's time with a third site

A Certain Dark Item is the worked example, and it is a self-inflicted one. AnimeSchedule
said **Oct 8, 11:30 AM**. Crunchyroll's lineup said **Oct 9**. The rule above resolves this
exactly: take Oct 9 from the platform and 11:30 AM from AnimeSchedule. Instead a third
site (anime-calendar.net) was fetched, its "13:30 UTC" was converted to 9:30 AM ET, and
that was written in as `Time confirmed: yes` — discarding the correct time from the
correct source, and marking a guess as verified. It did not air at 9:30.

Two hard rules out of it:
1. When the hierarchy already answers, **stop**. A third source is for breaking a tie the
   hierarchy cannot, not for re-opening one it has settled.
2. `Time confirmed = yes` means an **observed release** or a **first-party platform
   listing**, and nothing else. Never an aggregator, however precise its number looks.
   (As of Oct 9 only 7 rows qualify — that is the right order of magnitude, not a gap.)

### Early-stream services shift the apparent date

A Certain Dark Item streams on **ABEMA a day before the TV broadcast**, so listings
legitimately disagree by one day: Oct 8 for the early stream, Oct 9 for the broadcast the
Crunchyroll sub follows. A listing one day early is often this, not an error — and it is
the same shape as Overgeared's Prime-Video-Japan early stream. Check for an early-stream
note before "correcting" a date.

**It works the other way too: the platform's lineup post can carry the TV date.** *The Fledgling
Demon Lord's Starter Shop* sat on Mon Jan 4 because Crunchyroll's Dec 15 lineup said so. It was
already up on **Thu Dec 31, 9:30 AM EST**, four days ahead of Japanese TV, as Crunchyroll News had
said on Dec 21. Before a premiere week, check each show's own Crunchyroll page: it states "Series
premiere starts <date>", and a web search for the title brings that line up even though the page
itself needs JavaScript. That date beats the lineup post.
*Red Riding Hood* was the same (Jan 11 on TV, Jan 3 on its series page), so do this for the whole
premiere month, not only the first week: one search restricted to `crunchyroll.com` for "Series
premiere starts January" returned ten pages at once. An AnimeSchedule show-page note ("Streamed
three days earlier…") is the prompt to check, but it often means Prime Video **in Japan**.

### The broadcast-vs-stream trap (cost: 10+ wrong times)

LiveChart's time is when it airs on Japanese TV. The Crunchyroll sub lands **30–90 minutes
later**, and the gap is per-show, not constant:

- Magic Repo Man — broadcast 12:30 PM ET, stream **2:00 PM** (90 min)
- The Exiled Heavy Knight — broadcast 11:26 AM, stream **12:30 PM** (64 min)
- TOUGEN ANKI — broadcast 11:30 PM JST, stream **12:00 PM ET**

A bulk time-diff against LiveChart will show lots of "matches" that are all wrong in the
same direction. **Diff against AnimeSchedule.**

~~Netflix/Prime/Disney+ are platform drops on a US clock (midnight PT = 3:00 AM ET).~~
**That rule was wrong for weekly simulcasts and has been withdrawn (Nov 6).** It put
*Ramparts of Ice S2* at 3:00 AM (real: right after the 23:56 JST broadcast, 10:30 AM EST)
and *Tokyo Revengers* at 3:00 AM (real: 2:00 AM JST Saturday = noon EST Friday) for five
weeks. Neither 3:00 AM was ever observed — the rule supplied the number. What actually holds:
- **All-at-once originals** (Cyberpunk: Edgerunners 2, Fool Night, Bass X Machina) drop at
  midnight PT = 3:00 AM ET. `US-anchored`.
- **Weekly simulcasts of a Japanese TV show** on Netflix, Disney+ or Prime drop shortly
  after the Japanese broadcast, on Japan's clock. Unanchored. Take the time from
  AnimeSchedule's SUB column, exactly as for Crunchyroll.

**But do not assume AnimeSchedule is wrong for non-CR platforms — check.** The Oct 9
Saturday audit went both ways:
- *Ranma ½ S3* (Netflix) — calendar 11:55 AM was RIGHT, AnimeSchedule's 1:00 PM wrong
- *Seven Knights of the Marronnier Kingdom* (Prime) — AnimeSchedule's 11:00 AM was RIGHT,
  the calendar's 5:25 AM wrong by nearly six hours

So "non-CR means distrust AnimeSchedule" is too crude. Treat AnimeSchedule as the default
for every platform, and confirm non-CR entries against a platform-specific source
(whats-on-netflix, a Prime/Disney listing, a release-time article) before accepting or
rejecting it.

### A pre-premiere date is a placeholder too — the platform's date wins

*Devils' Crest* sat on **Thu Nov 5, 10:01 AM** because that was AnimeSchedule's
pre-premiere entry. Prime Video had announced **Friday Nov 6** since July, and every source
(Prime's own PR, ANN, Wikipedia) said so. It premiered Nov 6 at 7:01 AM EST with two
episodes. The rule already said "platform wins on dates"; the row broke it because the
aggregator's number looked more precise. A pre-premiere AnimeSchedule row is a guess at
both the date and the time.

### Read the JPN column and the SUB column separately

*Blue Box S2* and *Yozakura S2 P2* both carried the Japanese broadcast time as the platform
drop, with a caveat that said the opposite ("AnimeSchedule reads 4:00 AM (Japanese
broadcast); 3:30 AM here is the Netflix drop"). AnimeSchedule's 4:00 was the SUB column and
3:30 the JPN column — the labels were swapped when reading. Quote the column name when
copying a time.

### The week timetable is the fastest full sweep

`animeschedule.net/?year=2026&week=NN` lists every show on every day with JPN / SUB / DUB
times. One fetch per week covers the whole grid, and it shows the **weekday** as well as
the time — that is how *Genso Suikoden* turned up on Tuesday while the calendar had it on
Saturday, and how *Battle Spirits [Re] ZEKKAI NO KU* (airing since Oct 6, in no lineup
reprint) was found. Diff it three ways: wrong time, wrong day, and any SUB entry not on the
calendar at all. Then confirm writes on the per-show page.
Two cautions: pick a week entirely on one side of a DST change (week 44 was labelled "EDT"
while its Sunday Nov 1 values were already EST), and remember some entries are "hidden by
filters", so absence from the timetable is not evidence a show stopped.

### Re-read AnimeSchedule AFTER a show has aired

Its pre-premiere numbers are estimates; it corrects them once episodes actually drop. The
whole Oct 3 Saturday cohort was entered from a pre-premiere read and **seven of those
times were wrong**. A re-read a week later matched the observed times. Build the habit:
for anything entered before it aired, re-check the time once it has.

### Use the PER-SHOW page, not the seasonal list

The seasonal list is one fetch covering everything, which makes it tempting for bulk
diffs. It is also the less reliable view: it gives a single number per title, and that
number is sometimes the raw and sometimes the sub, and **it changes between reads**.
VERTEX FORCE read 11:00 AM on Oct 9 and 12:00 PM on Oct 10; its per-show page says raw
10:30 AM, **sub 12:00 PM**. HORROR COLLECTOR read 10:45 AM then 1:15 PM; per-show says
10:45 AM is the raw.

The per-show page lists raw and subs separately, so you can see which you are reading.
Use the seasonal list to find candidates and spot gaps; confirm every time you actually
write from the per-show page.

### An aired entry beats a projection, on AnimeSchedule too

AnimeSchedule mixes two kinds of number: entries for episodes that have **aired** (their
status class is `aired`, and they get corrected) and **projections** — the per-show "next
episode" line and every `unaired` timetable entry. Write from aired entries.

The Nov 6 sweep read projections in three places and got all three wrong:
- *Psyren* was moved 10:30 → 11:30 AM EDT reference off the Nov 2 entry. Nov 2 was the
  recap week, and that one entry was never corrected; the aired entries either side
  (Oct 19/26 at 10:30 EDT, Nov 9/16 at 9:30 EST) said 10:30 all along. Reverted Nov 19.
- *Case Closed* and *Star Detective Precure!* were "confirmed" at 6:30 AM / 7:30 PM EST
  from projections. Their aired subs after DST stayed at 7:30 AM / 8:30 PM (see DST, §7).

Method that worked on Nov 19: fetch week timetables on **both sides** of a change
(weeks 43–49), keep only `aired` SUB entries, and diff those. A time that moved by exactly
an hour across Nov 1 means the row follows Japan; one that held still means a US clock;
anything else is a schedule change — **if it holds for two weeks**.

*Red River* is the counter-example, from that same sweep. Its single Nov 17 aired entry read
1:35 PM EST, an hour later than the weeks before, and the row was moved and US-anchored on
it. The next two aired entries (Nov 24, Dec 1) were back at 12:35 and 12:30, and the per-show
page gave 12:30 for Dec 8. One aired entry is one release, exactly as with an observation
(§1, Paw & Palaces). Change a slot only when two consecutive aired entries agree, and when
only one has moved, note it in the caveat and re-check next sweep (*DARK MACHINE* moved
1:15 → 12:45 → 12:55 PM across Nov 24 / Dec 1, and was set to 12:55 on the second).

`animeschedule.net/sub?year=2026&week=NN` is the SUB-only timetable; each entry carries a
`data-route` (the per-show slug), its status class and an ISO `<time datetime>` in the
site's default Central time. `sources.py` reads this page and matches slugs to rows through
the AniList link on each show page (`routes.json`).

### Only an observed airing is really reliable

Paw & Palaces aired at **7:00 AM ET** — hours before anything predicted, and AnimeSchedule
had no entry for it at the time. Every aggregator figure is an estimate until a show airs.
When Ben reports a time, that is the single best datum available; set `Time confirmed = yes`
and stop chasing it.

But **one observation is one release, not a weekly slot.** That Oct 10 sighting was
episodes 1–4 posted together on a Saturday; the weekly slot turned out to be **Wednesday,
9:30 AM EST** (Ben, Nov 18), which AnimeSchedule's aired entries had shown since Oct 14.
The row sat on Saturdays for six weeks because the premiere drop was copied as the cadence.
When a premiere carries several episodes, or lands on a different day from the listings,
check the second week before setting `Schedule` from it.

### A schedule-grid entry is not proof a show aired

LiveChart's daily schedule still lists "One Piece EP1181" every Sunday while the anime is
on break until 2027. Grids project forward from a slot; they do not know about hiatuses.
Confirm against an episode list or a news item before concluding a show is back — and
before concluding a calendar row that says "ended" is wrong.

---

## 2. Absence is not evidence

When an aggregator shows no streaming platform, that means **unknown**, not **unlicensed**.

This cost four separate misses:
- *I'm Dating a Dark Summoner* — LiveChart blank, HIDIVE was carrying it
- *Mission: Yozakura Family S2 P2* — LiveChart blank, Disney+ was carrying it
- *Magic Repo Man* + 6 others — researched and dropped on Sep 30, Crunchyroll announced
  them as acquisitions **that same day**

**Rule:** an in-window title with no announced platform goes in as `Platform = TBA` with a
caveat — never omitted. A TBA row is visible and gets rechecked; an omitted row is
invisible and silently wrong. Only *remove* a title confirmed on an unsupported service
(e.g. Duel Masters LOST → YouTube).

The TBA rows do resolve, in both directions. In the Oct 9 sweep: TANK CHAIR → Prime Video,
Dragon Ball Super: Beerus → Crunchyroll (both kept), while *Even the Student Council Has
Its Holes!*, *Magical Girl Raising Project: Restart* and *My Girlfriend's Friend* all
turned out to be **OceanVeil** exclusives and were removed.

**OceanVeil is a real competitor now picking up fall simulcasts, and it is not a supported
platform.** Check it before assuming a title is unlicensed — and watch for it taking
titles that would previously have gone to Crunchyroll. (As of mid-October it was reported
to have payment-processor trouble; if it folds, its exclusives may move somewhere
supported, so re-check them.)

**Unsupported services seen so far:** YouTube (Duel Masters LOST, *Genso Suikoden* until
Nov 10 — see below,
*Welsh & Shedar*, *Ghost Meets Gal!*), OceanVeil (fall titles incl. *Even the Student
Council Has Its Holes!*, *Kamui: He's Behind You*, *The Lonely Snow Widow and the Cursed
Ring*, *Now That I Can Control Reality With a Mouse Cursor*), iQIYI (donghua), and
**Ani-One Asia** — a YouTube-channel licensor whose titles are Asia-only and show "may be
unavailable in your region". An OceanVeil title getting an English dub (Student Council,
Nov 7) is still OceanVeil — Aniplex of America produces the dub *for* OceanVeil.

### Dubs are not tracked (Ben, Jan 1)

The calendar lists subtitled releases only. Dubs tend to arrive **1 to 3 weeks after the subtitled
episode** (a few come the same day), so they keep filling Crunchyroll's "New Episodes" row after a
show's run has ended.

- Never add a row, an episode, a date or a platform for a dub, and never take a time from one.
- A dub still coming out doesn't extend a run, reopen a finished one or mean a title is missing. On
  Jan 1 *The Apothecary Diaries* S3, *The Iceblade Sorcerer* II and *The Exiled Heavy Knight* all had
  new dub cards, one to two weeks after their subtitled runs ended.
- **One thing a dub does prove: the subtitled episode is already out.** If a dub appears for an
  episode the calendar has in the future, the calendar is late: check the sub. *The Fledgling Demon
  Lord's Starter Shop* was caught that way on Dec 31, from a dub card, four days early.
- Read a story that mentions a dub for what it says about the subtitled release ("January 9
  premiere, same-day English dub") and ignore the rest. Leave dubs out of sweep reports.
- The audio the subtitled release itself carries isn't a dub in this sense: "Chinese Dub" on a
  donghua (*Star Gate*), or the Japanese dub of *Paw & Palaces*. Those are tracked.

`--check` rejects a row whose title or type names a dub. `sources.py` marks such text `(DUB)` but
hides nothing: a first version moved dub headlines out of the leads, and a review showed it would
have buried real premiere dates and delays. Both use `is_dub()` in `build_calendar.py`.

### Crunchyroll News covering a show is not Crunchyroll streaming it

*Genso Suikoden* was a Crunchyroll row for a month. Crunchyroll News had run its visuals
and trailers, and an Italian site said "in arrivo su Crunchyroll". It streams free on
Konami's own YouTube channel (ANN, Oct 3) plus Ani-One Asia. Crunchyroll News reports on
the whole industry, including other services' shows. A platform is confirmed only by its
lineup post, a title page, or a licence announcement.

### A Crunchyroll lineup entry is not a US licence: read its Availability line

Every title in Crunchyroll's seasonal lineup carries an "Availability:" list of regions. In Winter
2027, *One-Punch Man Season 3 Part 2* is in the lineup but for "Mexico, Central America, South
America, Europe, …" only: not the US or Canada (Part 1 was Hulu in the US). Check that the list
covers North America (or says "Worldwide, excluding Japan and China") before writing
`Platform = Crunchyroll`; otherwise the row is `TBA` until a US platform is announced.

### A reprint's date can be the reprinter's guess

*Huo Wang* went on the calendar as "premieres Wed Dec 9" from Anime UK News' reprint of the
lineup. Crunchyroll's own article (full text in the news RSS, §4) gives "Saturday at 2:00 a.m.
PT", and AnimeSchedule's first sub entry is a Saturday. Read the platform's own text when it is
reachable; the RSS item for the lineup post holds the whole article.

### A removal is not permanent either

*Genso Suikoden* was removed in October as a YouTube / Ani-One Asia title, which was
correct at the time. On **Nov 10** Crunchyroll picked it up as *Suikoden: The Anime*,
posting episodes 1–6 at once and then going weekly (Tuesdays 9:30 AM ET). Nothing on the
calendar pointed back at it, so it only surfaced because the AnimeSchedule timetable diff
listed a Crunchyroll SUB entry with no row. Each sweep, re-check the titles removed for
being on an unsupported service — the OceanVeil exclusives especially (§2, payment trouble).
A mid-season pickup's backlog goes in `Double dates` as `date:N` (§7).

### The TBA rule cuts both ways — don't invent a platform either

*With Vengeance, Sincerely, Your Broken Saintess Season 2* was added to the calendar as a
Crunchyroll title on Oct 16 and removed a day later: it is an **Ani-One Asia** licence,
streaming in parts of Asia only.

This was avoidable and is the §1 mistake wearing different clothes. The Anime UK News
thread — the documented best cross-platform source — listed it under *"Also broadcasting
(platform not listed)"*, i.e. explicitly **not** under Crunchyroll. That answer was then
overturned by thereviewgeek, a site this very file already flags for getting ET
conversions wrong. One weak secondary source beat the strong one, again.

So: when a title is absent from every platform's list, the rule in this section says enter
it as **TBA** — it does not license assigning a platform on thin evidence. TBA would have
been correct here and harmless. Assigning "Crunchyroll" put a show on the calendar that
Ben cannot watch.

**Prime Video stealth-adds titles with no announcement.** TANK CHAIR and The Seven Knights
of the Marronnier Kingdom both appeared there unannounced; only the Anime UK News thread
caught it. Prime will not tell you.

---

## 3. Lineups get amended

Crunchyroll announced Fall 2026 on **Sep 15** and added **nine more titles on Sep 30**.
A sweep diffing only against the original post misses them — this happened even during a
full 141-row audit.

Each sweep must also search for:
`"<platform> adds <season> <year> anime"` · `"new simulcast acquisitions"` · `"lineup update"`

---

## 4. Check every platform's own source

Sweeps were Crunchyroll-centric for weeks. HIDIVE published its Fall lineup on Sep 21 and
it was missed through two subsequent sweeps because nothing ever read HIDIVE's own page.

- **Crunchyroll** — `crunchyroll.com/news/seasonal-lineup/` (JS-rendered; use a reprint).
  News RSS *is* directly fetchable: `cr-news-api-service.prd.crunchyrollsvc.com/v1/en-US/rss`
  (newest 50 stories, with full article text; `sources.py` adds the daily archive)
- **HIDIVE** — `news.hidive.com` (JS-rendered SPA, no RSS; use comicbook.com or Anime UK News)
  Its "Watch <season> Simulcasts" post states each show's time in EST and UTC, and is updated as
  shows are added. The page needs JavaScript, but a web search for it brings the times up.
- **Netflix** — whats-on-netflix.com (feed read by `sources.py`), ANN
- **Disney+ / Hulu** — whatsondisneyplus.com (feed read by `sources.py`; carries titles CR does not)
- **Prime Video** — ANN / LiveChart licence notes
- **Best single cross-platform stop:** the Anime UK News forum "Autumn 20XX Simulcast
  Line-up" thread — it caught HIDIVE, Netflix and Disney+ gaps in one pass

---

## 5. Long runs are not unbroken

`finale = premiere + (episodes − 1) weeks` is wrong for multi-cour shows in two ways:

1. **Split cours** — *Slime S4* cour 2 ended Sep 25; cour 3 is July 2027
2. **Recap/break week** — *Sorry About My Little Brothers* skipped Sep 25, shifting every
   later episode by a week

Both silently project episodes that do not exist. `--check` now warns on any run of 22+
episodes with no `Explicit end` and no `Skip dates`. Resolve the warning by actually
checking, then note what you found in `Caveat` (mentioning "cour") to silence it.

**A cour-2 trailer in the news feed is a signal to check for a break** — it appeared for
both Slime and Sorry About My Little Brothers before each gap, and was read past both times.
It is *not* proof of a break: Red River ran straight through its own "2nd part" promo.

### One show, two titles

*TEMPAL ~Item no Chikara~* sat on the calendar beside *Overgeared* from Sep 27 to Oct 22,
showing the same show twice every Sunday. TEMPAL is the Japanese broadcast title (from the
Korean webtoon 템빨); Overgeared is Crunchyroll's English title. The Sep 27 LiveChart
result literally read "OVERGEARED (TEMPAL ~Item no Chikara~)" and it was still added as
a separate row. Before adding any title found under a romaji or original-language name,
check LiveChart's English-title line and search the sheet for the English title. A new
row landing on the same platform, day and time as an existing one is the tell — though
plenty of genuinely different simulcasts share a slot, so it is a prompt to check, not
proof.

### Use the platform's English title, exactly

*Devils' Crest* was on the calendar as **"Demons' Crest"** from the day it was added until
Ben caught it on Nov 6, through two sweeps that researched the row's date and time. Prime
Video and ANN both say *Devils' Crest*, and the Nov 6 searches returned that title while
the row was being edited, but nobody compared it with the row. The `Title` must match
the platform's listing character for character, because that is what Ben searches for in
the app. When you research a row, check its title against the platform's own listing as
well as its date and time. When you rename a row, add the old name to the caveat so
searching for it still finds the row.

### Saturday-morning JP shows are FRIDAY evening Eastern

*Sgt. Frog* airs Saturday morning on TV Tokyo, which is Friday ~9:00 PM ET. It sat on the
Saturday grid for three weeks. Any JP morning slot lands on the previous evening in ET —
compute the ET date from the JST time; never copy the JST weekday.

### Carryover rows end silently
Three shows had finished weeks earlier and were still projecting episodes: *The Drops of
God* (ended Sep 18), *The Classroom of a Black Cat and a Witch* (Sep 20), *Liar Game*
(Sep 28). Any `Carryover` row with no `Explicit end` needs a periodic liveness check
(these were `Platform = Continuing` rows before Nov 6; see §7).
It happened again on Nov 6: *MAO* ended Sep 26 (26 eps) and was still projecting six weeks
later. Its caveat said "cour 2 confirmed airing (ending-theme MV released Sep 26)". An MV
on the finale date is a finale signal, not proof the show continues.
*Link Click S3* Part 1 ended Oct 23, a week before the 12-episode estimate. When the dub
keeps running on the same platform, the sub's ending is easy to miss.

### AniList's airing schedule shows breaks and doubled premieres

AniList's GraphQL API (`Media.airingSchedule`, one dated node per episode) is the cheapest
cross-check for the two things `releases()` cannot guess. On Nov 19 it showed breaks the
calendar was projecting through (*Blue Box S2* Nov 1, *#I'm Looking For a Zombie* Nov 7,
*Goblin* Nov 9), two-episode premieres (*Secret Saint*, *Goblin*, and *Magical Explorer*'s
Sep 26 Japanese premiere) and counts (*TOUGEN ANKI* is 12, not the reported 24). When
AnimeSchedule's episode numbers drift from the calendar's by one, a skip or a double is
almost always the reason.

Its limits: **future nodes past the announced episodes are projections**, like any grid
(§1). *Romelia* was kept at 24 back-to-back on Nov 19 because AniList's schedule ran to
episode 24 in March, against its own headline of 12; the official site had announced on
Oct 31 that Part 2 premieres in **April 2027**, so Part 1 ended at 12 on Dec 19. *TANK
CHAIR* (12 episodes) and *Sgt. Frog* (cour 2 TBA) had AniList nodes running into 2027 too.
When the headline count and the schedule disagree, search for a cour-2 date before believing
the schedule. Also, the first page of nodes can be years old for long
runners (*Case Closed*), and it is an aggregator, so `Count confirmed` stays blank unless
a first-party or Wikipedia source agrees. It needs a User-Agent and allows ~30 requests a
minute; batch with `id_in`.

### AnimeSchedule's "F" marks the finale: diff the calendar's finales against it

An episode label ending in `F` on the timetable ("Ep 12F") is the run's last episode as
AnimeSchedule knows it. On Dec 23 a diff of every row's last release against those markers
found three rows projecting a "24 back-to-back" second cour that does not exist: *Aoashi S2*
(12F Dec 20; Crunchyroll News: Part 2 in April 2027), *Black Clover S2* (13F Dec 26, the
season finale) and *Psyren* (10F Dec 28). All three counts had come from an aggregator's
projected schedule or a "24 to 26 episodes" estimate, not a cour announcement. The `F` is an
aggregator's too, so confirm it (a finale article, a cour-2 date, AniList's `FINISHED`), but
any row running past an `F` needs checking. The reverse also happened: *From Far Away* had
ended on the calendar at the 12-episode default while its cour 2 was announced for Jan 3.

### The New Year break is the default, not the exception

The Dec 16 sweep found four December/January gaps the rows were projecting straight through:
*Magic Knight Rayearth* (cour 1 ended at episode 10 on Dec 9; cour 2 Jan 6), *Nia Liston*
(off Dec 29), *Dragon Ball Super: Beerus* (off Jan 3) and *Sgt. Frog* (cour 2 Jan 9). The Dec 1
sweep had written "assumed back-to-back across the new year" on Rayearth. From late November,
treat every show crossing Dec 31 as unverified until a delay notice, a cour-2 announcement or
the platform's winter lineup ("series continuing from fall" lists the return dates) settles it.
AnimeSchedule's `unaired` entries for those weeks are projections and missed the Beerus break.

The Dec 30 sweep found the break on the Japanese side, not just the platform's: TV schedules on
Sat Jan 2 / Sun Jan 3, 2027 dropped *Case Closed*, *Star Detective Precure!* and *Marronnier*
together. AnimeSchedule's per-show pages said "delayed by a week due to the New Year holidays";
AniList still projected *Case Closed* for Jan 2. When three shows on the same weekend go `delayed`,
check every other show on those days. A break in January goes in both workbooks' rows, so the
Dec 31 comparison in `--check` stays clean.

### Topping up next year's workbook early pulls in this year's undated titles

`--new-year 2028` in December 2026 copied every undated 2027 title (*April 2027*, *Fall 2027*,
*2027*) into the 2028 workbook, where those `Schedule` labels are wrong. It also copied the
perpetual weekly rows (*Case Closed*, *Rilakkuma*). The Dec 23 and Dec 30 sweeps both reverted the
2028 workbook to its one announced row. Until `new_year()` skips titles undated in an earlier year,
review what it adds and keep only the rows that belong to the new year.

### A previous season's slot is not this season's time

*Twisted-Wonderland: Episode of Savanaclaw* carried 9:45 AM ET "assumed from season 1" for six
weeks. Disney+ Japan's own schedule for the new season says 17:00 JST (3:00 AM EST), and
AnimeSchedule agreed. A time copied from an earlier season is a guess, like any placeholder:
mark it as one in the caveat and replace it as soon as the new season's schedule is published.

### Recap weeks
*Psyren* aired a recap instead of episode 5 on Nov 2. A recap is a `Skip date`, since it is
not in the episode count. AnimeSchedule's per-show page flags these as "Delayed" / "On
break this week".

---

## 6. Ben's reports are primary sources

He watches these on the actual platforms. He has been right **every single time** —
Victoria of Many Faces, Chainsmoker Cat, Tomb Raider King, Ramparts of Ice, Overgeared,
HIDIVE's lineup, Exiled Heavy Knight's time, Slime, Magic Repo Man's date, and its time,
A Certain Dark Item's time, Paw & Palaces (its premiere time, then its weekly Wednesday slot),
Broken Saintess's platform, Devils' Crest's premiere day (Nov 6) and its title, and Fledgling Demon
Lord's premiere day, Star Gate's double premiere and the missing MONOGATARI special (Dec 31). When he says "some shows are still on the wrong day", the Nov 6
sweep found two: Devils' Crest and Genso Suikoden.

**Reading his Crunchyroll "New Episodes" screenshots (Dec 31).** Times are his local ones (ET), and
subs and dubs get separate cards. Set times from the "Subtitled" ones; for a "Dubs" card see §2. "Episodes
1-2" is a run of episodes. "2 Episodes" is a count of items: on a "Dubs" card it can be one episode
in two languages, and on *MONOGATARI Series* it was a two-part special. "Chinese Dub" on a donghua
is the original audio. A show inside a bigger series (*Wazamonogatari Karen Ogre*) appears under
the series' name. Specials like that one are in no seasonal lineup, so a "Subtitled" or original-audio
card with no row on the calendar is a missing title, not noise.

When his observation conflicts with a source, **the source is wrong.** Fix the data first,
then work out which source misled and write the lesson down here.

Don't correct a date while keeping the reasoning that produced it. Overgeared was moved
Sep 27 → Oct 2 → Sep 27 → Friday → Sunday, because each fix addressed the symptom and kept
the bad premise (that Crunchyroll follows the Japanese TV broadcast — it follows the early
stream track).

---

## 7. Schema notes

| Column | Meaning |
|---|---|
| `Platform` | One of Crunchyroll, HIDIVE, Netflix, Hulu, Prime Video, Disney+, TBA. **`Continuing` is retired** (Nov 6): it hid where a show streams. Put the real platform here and `yes` in `Carryover`. `--check` errors on it. |
| `Schedule` | `Wed · Jul 8` dated · `Saturdays` weekly · `Fall 2026` / `April 2027` / `2027` undated · `Released Jun 19` past one-off · `All at once · Oct 20` scheduled batch drop (always tagged "All episodes", count or not) |
| `Skip dates` | ISO dates the show does NOT air. Each pushes the finale a week later. |
| `Extra dates` | ISO dates it airs OUTSIDE its weekly slot (early premiere). Each comes out of the run's total. |
| `Double dates` | ISO release dates that carry two episodes (two-episode premiere). Each counts 2 toward `Episodes`, so the run ends a week sooner. Replaces the old "Two-episode premiere" note. `date:N` carries N episodes, for a platform that posts a backlog when it picks a show up mid-season (`2026-11-10:6`, Suikoden). |
| `First episode` | Starting episode number. Needed only for the second half of a split season (`Part 2`, `Cour 2`, `final part`, `Continuing cour` in `Type / Studio`), whose numbers are otherwise hidden because they may continue the first half's count. |
| `Carryover` | `yes` for a series running in from an earlier season. Carryover rows get no Premiere or Returns tag, and show episode numbers only when `First episode` is set (a run carried into a new year's workbook continues its numbering that way). |
| `Also on` | A second supported platform carrying the same show (comma list). The platform filter matches it too. |
| `US-anchored` | `yes` for US-clock drops (Netflix midnight PT) so they don't shift at DST |
| `Time confirmed` | `yes` only when verified against an observed release or a first-party platform listing |
| `Explicit end` | Overrides the computed finale. Set it whenever a run is known to stop. |
| `Note` | One short fact shown under the title in the show sheet ("Prime exclusive"). Not a place for hype ("Major return") or anything the page already shows (episode counts, "Now airing"). |
| `Type / Studio` | `Kind · Studio` (e.g. `Sequel (S2) · MAPPA`). The page splits it at the last ` · ` into Series and Studio. |
| `AniList ID` | The show's AniList entry (`anilist.co/anime/<id>`), used for cover art and the sheet's AniList link. `none` = checked, not on AniList (Dreamland, Bass X Machina). Filled by `--fetch-covers` for confident matches only; see "Cover art" below. |

### One workbook per year (Ben, Dec 1)

A workbook holds one calendar year: every `Schedule` date is read in that year, so a title
starting in January 2027 cannot be written into the 2026 workbook. Until Dec 1 that limit
meant 2027 facts were only listed in reports and caveats (*Romelia* Part 2, *Giant
Ojosama*, *MARRIAGETOXIN* S2, *Slime* S4 Part 3, *One Piece*'s return, *Precure*'s finale),
and nothing put them on a page.

**Rule: when an update belongs to a year that has no workbook, create that year's workbook
and record the update in it, in the same run.** Don't park it in a caveat or a report.
The scheduled sweep and lineup-sweep tasks follow this rule too (their prompts were
updated on Dec 1). `--new-year` adds a year beside the old one and never changes the old
workbook.

**Next year's calendar is started at the beginning of December** (Ben, Dec 23), by the Dec 1
sweep, even when no January title has been announced yet.
```
python3 build_calendar.py --new-year 2028 --today <today>   # starts from 2027's workbook
```
**Run it every December even if the workbook is already there.** An announcement can start a
year early: the Dec 23, 2026 sweep made 2028's for one row (*Slime* S4 cour 5), and it held
none of the shows that will run into 2028. The command then adds only the titles that are
missing and leaves the existing rows alone, so running it twice is safe. From Dec 1 `--check`
warns until the workbook exists and lists every show that runs into it. Until it is topped
up, both pages show those runs from the older workbook.

It builds the new page and rebuilds the previous year's, so the two link to each other. (Until
Dec 23 the command defaulted to the 2026 workbook whatever the year, and would have started
2028 from the wrong one.)
This is not a destructive rollover: the earlier workbook and page stay as they are, and both
are built, checked and published. Then add the new rows, run `--fetch-covers --data` on the
new workbook, commit the workbook and its built page, and add the year's checks (see Tests).

What `--new-year` does (`new_year()` / `carry_forward()`):
- keeps every show still running on Jan 1 and every undated title; drops the finished ones;
- restarts each dated run at its **first release of the new year**: `Schedule` becomes that
  date, `First episode` the episode it carries, `Episodes` what is left, and only the new
  year's skip / extra / double dates survive. *Psyren* (13 eps) became `Mon · Jan 4`, first
  episode 11, 3 episodes. Its caveat says it was carried over;
- marks them `Carryover` and rewrites the S/T cooldown formulas;
- if the workbook already exists, adds only the titles it lacks.

**A run that crosses Dec 31 lives in both workbooks** — Dec dates in the old one, Jan
onwards in the new one. When a sweep changes such a show (a delay, a time, a count), edit
**both** rows. A skip date in January goes in the new workbook; a skip in December shifts
every later episode, so the new workbook's `Schedule`, `First episode` and `Episodes` move
too. Re-derive them with `carry_forward()` rather than by hand.

On the page, a carried run reads as **Airing now** from its first day ("Ep 11 of 13"),
because the payload's episode total counts from episode 1 (`First episode` − 1 + `Episodes`).

### The years are linked and must behave as one calendar (Ben, Dec 23)

Each year is its own page, but moving between them should be close to unnoticeable. The build
finds every workbook in the folder, so links need no upkeep. What holds it together:
- **Header year switch** (`year_switch()`): this year and its neighbours, at most three. It
  keeps the view you are in.
- **Week buttons run on.** Next on the last week opens the following week on next year's page;
  Previous does the reverse. No dead ends.
- **The week of New Year's is the same on both pages** (`link_years()`). Before this, each
  page showed only its own half: 2026's was missing five premieres on Jan 1–3. Each side of
  Jan 1 comes from that side's workbook, and next year's reaches to Jan 8, so "the next seven
  days" is complete through Dec 31. Borrowed shows carry `o` (their year) in the payload, are
  scheduled, and stay out of the directory and counts.
- **Now lives on one page.** "Up next" and "This week" lead to the year that has today. The
  main address moves on by itself on Jan 1, even before CI republishes.
- **What you were doing travels:** filters, My list and settings through `localStorage`;
  search, scroll position and keyboard focus through a one-use `sessionStorage` note. My list
  holds every year's stars. (It used to drop the ids a page didn't know, so starring on one
  year's page erased the other's.)
- **Search and My list reach across** to the neighbouring years, and saved links to a show or
  week that is on another year's page open it there.

Links are absolute (`SITE`) in the HTML and made relative only on the published site, because a
loose file or an embedded preview has no sibling page to open. Keep it that way.

Because each page holds some of its neighbours' data, **changing one workbook changes the pages
on both sides**: always `make build`, never just the one page. CI's stale-page check catches it.
`--check` warns when a show that crosses Dec 31 reads differently in the two workbooks; pages
use the later year's from Jan 1, but fix the stale row.

Undated titles for a later year use `Schedule` = `April 2027`, `Winter 2027` or a bare
`2027`. A sequel part's platform carries over only when the platform licensed the whole
season (Romelia, Slime S4); a new season stays `TBA` until announced (§2): MARRIAGETOXIN S2.

`covers.json` is shared by every workbook in the folder, and `--fetch-covers` keeps the
entries any of them uses. (Its first version pruned to the one workbook it ran on, and
dropped the 2026 covers when it ran on 2027.)

Publishing: CI builds, checks and publishes every year's page under its own name, and
`index.html` (the main link) is the page for the current year in US Eastern time, or the
latest earlier one. A scheduled CI run on Jan 1 makes the switch without a push.

Episode numbers, premiere/finale tags and finale dates are all **computed** by
`releases()` in `build_calendar.py` from these columns. Never type them into a note.
`--dump-airings "Title"` prints exactly what the page will show for a row.

`Shows!W1` holds "today" for the Status formulas — **not U1**, whatever older docs say.

**Deleting a row breaks every later row's Status formula.** openpyxl's `delete_rows()` does
not rewrite references. By Nov 6, 56 rows were computing Next Check Due / Status from the
row below them (Sgt. Frog on row 149 read Q152), so the Status column in Excel was wrong
for over a third of the sheet. `--check` now warns on any cooldown formula that points at
another row. After deleting a row, rewrite S/T for every row so each points at its own row
(`=IF(Q{r}="","",Q{r}+R{r})` and the matching Status formula), then re-run `--check`.

### Cover art (added Nov 6)

Every slot shows the show's AniList cover behind its text. Three pieces:
- `AniList ID` in the sheet is the **reviewed** link. `--fetch-covers` (`make covers`)
  searches AniList for rows without one and writes the ID only when the match is
  confident (score ≥ 0.97: exact title or synonym, right season, right year). Everything
  else is printed for review. Type the right ID, or `none`.
- `covers.json` is derived: image URLs, AniList's dominant colour, and `scrim`, the overlay
  each cover needs. The build only reads it, never the network.
- The page loads images from AniList's CDN (lazy, no referrer) and drops back to the plain
  slot when one fails. Art can be switched off in settings and is off by default under
  `prefers-contrast: more`.

**Matching traps found on the first pass (151 rows):**
- Long-running carryovers match specials and OVAs, not the series. *Case Closed* matched a
  2007 OVA and *One Piece – Elbaph Arc Part 2* a 2013 special. Use the TV entry (235, 21).
- A second cour has its own entry. *Ace of the Diamond … Cour 2* and *Elegy for the
  Henchmen Part 2* need the Part 2 IDs (213658, 213506), not cour 1's, even though cour 1's
  title scores higher.
- The previous part isn't this one. The January 2027 series *BanG Dream! MyGO!!!!! // Ave Mujica* sat
  on the calendar under the name and ID of *Prima Aurora*, the October 2026 film before it. Check the
  entry's format and start date, not only its name.
- A same-name older work isn't the show. *Dreamland* matched a 2018 film; the 2026 French
  series isn't on AniList at all. The score penalises an old start year for a new row.
- AniList's search misses on curly apostrophes, parenthesised alt titles ("Sgt. Frog
  (KERORO☆)") and hyphenated romaji ("Kaiki-gumi"). `search_terms()` tries those variants.
- AniList's English title often differs from the platform's (*Please Excuse My Younger
  Brothers* vs Crunchyroll's *Sorry About My Little Brothers*). The sheet's `Title` stays
  the platform's (§5); AniList is only for art.

**Legibility is measured, not eyeballed.** White text on a busy cover is the risk. For each
cover `covers.py` takes the band a slot shows (6%–72% of its height), slides a strip one
text line tall down it, and picks the lightest ink overlay at which the brightest 2% of
every strip still gives white text 4.5:1, plus a 3% margin. Overlays land between 0.41 and
0.59 (median 0.58). The left edge gets 0.14 more; tags sit on solid chips.

A first version measured the brightest 2% of the whole band instead. It looked fine, but a
pixel audit of the rendered page found text lines down to 3.3:1, because a bright patch
behind one line was diluted across the band. Measuring per strip fixed it. On Nov 6 the
audit covered 1,569 text lines across three desktop weeks, a 1,100px laptop and a 390px phone.
None fell under 4.5:1; the worst was 4.63:1.

If you change the slot layout (padding, focus point, column widths, text sizes), the band
and strip sizes in `covers.py` may no longer match what slots show. Re-run the audit:
render the page in Playwright with every cover loaded, record each text line's rect, hide
the text, and measure the 98th-percentile luminance under each rect.

### DST: stored times are EDT references

`Time (ET)` is always the **EDT** time. From the first Sunday of November the page subtracts
an hour from every row **not** marked `US-anchored`. Two rules follow:

1. **Decide the anchor per row, by what the release follows.**
   - Follows the Japanese broadcast → leave unanchored, it steps back an hour. This is most
     Crunchyroll and HIDIVE simulcasts, and Netflix weeklies that drop "right after" the JP
     broadcast (Ranma ½).
   - **But not every Crunchyroll sub follows Japan.** *Case Closed* (7:30 AM) and *Star
     Detective Precure!* (8:30 PM) held the same wall-clock time across Nov 1 while their
     broadcasts moved an hour earlier, so both are `US-anchored`. Settle each row from
     aired times on both sides of DST, never from the platform.
   - Pinned to a US clock → `US-anchored = yes`. Netflix all-at-once originals (midnight PT).
   - ~~Prime titles announced at a Pacific time (Marronnier: "8:00 AM PT")~~ — **wrong,
     withdrawn Nov 6.** Prime Video Japan's own press release says Marronnier releases
     "毎週日曜日午前0時(日本時間)", every Sunday at 0:00 JST. 8:00 AM PDT is just that time
     converted during summer. **A Pacific-time figure quoted during PDT is not evidence of
     US anchoring.** Look for the Japanese-language release, which states the JST anchor.
     Corroborated: Devils' Crest (21:00 JST) and TANK CHAIR both moved with Japan.
   - Anchored to a European clock (Dreamland, 19:00 Paris): Europe and the US both leave
     summer time by Nov 1, so the ET time is the same before and after. Mark `US-anchored`
     so the page does not subtract an hour.
   - Unknown → leave the default and flag it; the first post-DST episode settles it.
   - Don't use `US-anchored` as a shortcut to "show the EST time as it is" on a show that follows
     Japan. It looks right until US clocks change again in March, and then it is an hour early.
     *Devils' Crest* and *Suikoden* were both marked that way. Store the EDT reference (EST + 1 hour)
     and leave the row unanchored; the "starts after DST ends" warning from `--check` is then expected.
2. **A time copied from an EST source for a show starting after DST would be shifted an
   extra hour.** Devils' Crest was entered as "10:01 AM EST" and would have displayed 9:01.
   `--check` now warns on any unanchored row whose run starts after DST ends.

Verified Oct 23 across the Nov 1 boundary: TOUGEN ANKI 12:00 → 11:00, Ranma 11:55 → 10:55,
Dark Summoner flips on Nov 1 itself; Ramparts, Marronnier, Devils' Crest and Fool Night hold.

**Unsupported services, continued:** It's Anime (YouTube channel) — Magical Sisters
LuluttoLilly Cour 2 streams there and was removed Oct 23.

### Platform colours are validated — don't hand-edit them

The `--cr/--hidive/…` vars at the top of `calendar-template.html` were chosen with
the dataviz skill's `scripts/validate_palette.js` against the card surface `#211934`,
not by eye. Ben reported HIDIVE and Prime as hard to tell apart; the measurement found
the real problem was **three blues** (HIDIVE cyan, Prime blue, Disney+ light blue) with a
worst all-pairs normal-vision ΔE of **9.3**, far under the 15 floor.

HIDIVE → magenta `#c94f9e`, Disney+ → teal `#199e70`. Worst pair is now **15.0**
(Crunchyroll↔Netflix) and HIDIVE↔Prime went 17.1 → 27.7. Crunchyroll, Netflix, Hulu and
Prime keep their brand hues.

Two deviations are deliberate and should stay: `--tba` is near-neutral because it means
"platform unknown" and should read as absence (so it fails the chroma floor by design),
and cr/hulu/cont sit above the strict dark lightness band because the brighter steps
measurably separate better while still clearing 3:1 contrast.

When `Continuing` was retired (Nov 6), its validated amber `#ffc24b` became `--live`, the
page's single accent for now, next and today. It is never a platform colour, so no
platform is identified by it; it was already measured against all seven platform hues.

If you change any platform colour, re-run the validator on all eight and check the
all-pairs normal-vision floor — a single "nicer" hue can collapse a pair. Note the
method's own limit: with 8 slots **no ordering passes all-pairs CVD**, which is fine
here only because every colour sits beside its platform name (tabs, cards, legend), so
identity is never carried by colour alone.

---

## 8. Workflow

```
make install                               # once: pip install -r requirements.txt && npm ci
python3 sources.py                         # first: what the listings and feeds say that the calendar doesn't
python3 build_calendar.py --check          # validate; fix every error, read every warning
#   --data anime-calendar-data-2027.xlsx    # any command, for another year's workbook
#   make build / make check / make covers   # every year's workbook at once
python3 build_calendar.py --new-year 2028 --today <today>   # start a year's workbook (§7)
python3 build_calendar.py --dump-airings "Title"   # what the page will show for a row
python3 build_calendar.py --fetch-covers   # new rows: match on AniList, measure covers (review output)
python3 build_calendar.py                  # rebuild the HTML
make test                                  # pytest + --check + build pinned + verify.js
python3 live.py                            # after the deploy: is the published site right, and working?
```

### Architecture (since the Nov 6 redesign)

The build owns every scheduling rule. `releases()` turns each row into a list of releases —
ET date, exact UTC instant (or a date when the time is TBA), episode range, flags — and
`build_payload()` embeds them as `PAYLOAD` in the page. The page has **no schedule logic**:
it converts instants to the viewer's time zone with `Intl` and groups them by local day and
hour. Before Nov 6 the rules existed twice (Python validation, JS rendering) and drifted.
If a placement is wrong, fix `releases()` or the data, never the template.

A row is a film (one release) only when the **kind** in `Type / Studio` says so. Until Dec 31 the
check read the studio too, so weekly shows from BENTEN Film, MAHO FILM and bones film were tagged
"Film" and stopped after one episode. After adding rows, run `--dump-airings` on a few: a weekly
show with a single release is wrong.

The page has four views — Schedule (hour-banded week), Up next, All shows, Guide — plus a
show sheet with an .ics export. The no-JS fallback (`static_week()`, `static_shows()`) is a
snapshot in ET of the build week, so `--today` decides what Quick Look shows.

### Tests

- `tests/test_build.py` — unit tests on synthetic rows: skips, extras, doubles, multi-day,
  batch drops, carryovers, mid-cour numbering, DST in both anchoring modes, midnight
  crossings, validation messages, formula checks, rendering. Add a test when `releases()`
  or `validate()` changes. They don't depend on the sheet's data, except one test that
  the live sheet validates.
- `tests/test_sources.py` — `sources.py` on small synthetic pages and feeds, no network: reading a
  timetable, matching, what counts as a difference, archive gaps, and that an unreadable page
  is reported as a failure rather than "no differences".
- `verify.js` — runs the built page in jsdom with the clock pinned to 10:00 AM ET on the
  sweep date and `TZ=America/New_York`. Checks the no-JS fallback, views and routing,
  filters, search, My list, the show sheet, settings (Tokyo, 24-hour), .ics format (CRLF,
  75-octet folding, UIDs), then **sweep placements**: the right weekday and displayed ET
  time for every row a sweep changed, plus finished shows being absent. Add an assertion
  for each row a sweep changes and bump `SWEEP_DATE` in the Makefile and in `ci.yml`'s job `env:`.
  Weeks run **Mon–Sun**, so Nov 2–8 is one week.
- `smoke.js` — the year-independent jsdom check for every other year's page (loads, no
  script errors, complete directory, every view opens, opens on the expected week).
  `verify.js` stays the current year's page; when the calendar year turns, point
  `verify.js` (its defaults and week assertions), `SWEEP_DATE` and `VERIFY_BOOK` (Makefile and
  `ci.yml`'s job `env:`) at the new year's workbook and page. Done for 2027 on Jan 1: the 2026
  page now gets `smoke.js`.
- `years.js` — checks every pair of consecutive years: the New Year's week matches, the week
  buttons, switch, "Up next", search, My list and old links lead to the right page, and a
  preview stays usable. It reads titles and dates from the pages, so it needs no upkeep.
- `live.py` — the only check of the **published** site: every page is the committed one, the main
  address serves this year's, it opens on this week without errors, the years link up, the build
  isn't stale (over 20 days means the sweeps stopped), and covers due in the next two weeks load.
  Run it after every deploy.
- CI (`.github/workflows/ci.yml`) runs all of it on every push and PR, and fails if any
  committed `anime-calendar-<year>.html` is not what its workbook and the template build.
  Commit the rebuilt pages with every data change.
- **Publishing:** a passing push to `main` deploys the committed page to GitHub Pages
  (https://benheise.github.io/anime-calendar/, as `index.html` and under its own name).
  A sweep is not live until its PR is merged and that run's `deploy` job succeeds.

Always run the jsdom check before shipping. It has caught real bugs that `--check` cannot
see — a DST shift silently moving a Netflix batch drop to 2:00 AM, duplicate tabs, and
finished shows still appearing on the grid.

### The page must work inside an embedded preview

Ben opens the file in the app's file viewer, which shows it in an iframe built from the
file's contents (`about:srcdoc`). On the first redesign build, Up next, All shows and Guide
did nothing there. In a srcdoc frame a bare `href="#upcoming"` resolves against the
**host** page's URL, so each tab click navigated the frame away to a blank page, and
`history.pushState` throws a SecurityError. The tests never saw it because they ran the page
top-level and drove it by setting `location.hash`.

Rules:
- Every `href="#…"` link is handled by the document click handler (`go()`), with the
  default prevented. Don't add a link the handler doesn't route.
- `setUrl()` wraps every history call in try/catch. Views never depend on the URL changing,
  and `route(hash)` takes the hash as an argument rather than reading `location`.
- The "embedded preview safety" section of `verify.js` checks both: link clicks are
  cancelled, and tabs and the show sheet still work while `pushState` throws. For a real
  browser check, load the page in Playwright inside `<iframe sandbox="allow-scripts"
  srcdoc="…">` and click through every tab and a show.

The HTML is fully self-contained: it embeds every release as data plus a static snapshot,
needs no external file at runtime, and renders where scripts are blocked (iOS Quick Look).
Its only external requests are Google Fonts and the AniList cover images, and both fall
back gracefully (system fonts, plain slots).

---

## 9. Environment

- Shell network is allowlisted, and the list changes between sessions. On Nov 19 the shell
  reached AnimeSchedule, AniList's GraphQL API, the Crunchyroll RSS feed, and Wikipedia's API
  (but 429s after a few calls); on Dec 30 also What's on Netflix's and What's on Disney Plus'
  feeds. `sources.py` says when it can't reach one. For anything else, check with one `curl -w '%{http_code}'` before planning around it. When
  the shell is refused, **WebFetch reaches sites the shell cannot**; don't retry with curl.
- Send the generic User-Agent `anime-release-calendar/2.0 (+https://github.com/benheise/anime-calendar)`
  to third-party APIs, never anything personal.
- Crunchyroll News, HIDIVE News and ANN are JS-rendered or 403 to WebFetch. Go to reprints.
- Attachments are at `/root/.claude/uploads/<session>/`.
