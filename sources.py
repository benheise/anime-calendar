#!/usr/bin/env python3
"""
sources.py — check the calendar against every listing and feed we read, in one run
==================================================================================

  python3 sources.py
        Everything: AnimeSchedule's timetables (two weeks back, three ahead), AniList's
        airing schedules, and three news feeds (the last 21 days). Every sweep starts here.

  python3 sources.py --feeds --days 9
        The news feeds only. This is the weekly check between sweeps.

  python3 sources.py --only animeschedule        (or anilist, feeds)
        One source, for a second look.

  python3 sources.py --save-feed crunchyroll.json
        Add Crunchyroll's current feed to an archive file. .github/workflows/feeds.yml runs
        this every day and keeps the file on the `news` branch, because that feed can't be
        paged back and a busy week pushes a story out of it in about four days.

It checks every year's workbook at once and only reports: nothing here edits a workbook. The
findings are leads. CLAUDE.md §1–§5 says which source wins, and what an aired entry, a
projection or an observed time is worth.

Exit status: 0 when every source was read, 2 when one could not be. A source that can't be
read, or that answers with a page this script no longer understands, is reported as a
failure and never as "no differences".

Matching. AnimeSchedule knows a show by its page name (a "route"). Its show page links to
the AniList entry, and the workbooks hold AniList IDs, so the two are joined on that.
routes.json remembers the answers. It is also where to record decisions by hand:
  "row":  "Calendar title"     this route is that row, whatever its AniList ID says
  "skip": "why"                on a supported platform's list, but not for this calendar
Commit it when it changes.
"""

import argparse
import datetime
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import build_calendar as bc

UA = "anime-release-calendar/2.0 (+https://github.com/benheise/anime-calendar)"
UTC, ET = bc.UTC, bc.ET
ROUTES_FILE = "routes.json"
MINUTES = 5                       # smaller time differences than this are noise
NEAR = datetime.timedelta(days=3, hours=12)

AS_SITE = "https://animeschedule.net/"
ANILIST = "https://graphql.anilist.co"
CR_RSS = "https://cr-news-api-service.prd.crunchyrollsvc.com/v1/en-US/rss"
CR_ARCHIVE = "https://raw.githubusercontent.com/benheise/anime-calendar/news/crunchyroll.json"
WP_FEEDS = [("What's on Netflix", "https://www.whats-on-netflix.com/feed/"),
            ("What's on Disney Plus", "https://whatsondisneyplus.com/feed/")]
ARCHIVE_DAYS = 120

# AnimeSchedule's platform keys → the calendar's names. Anything else is unsupported.
PLATFORM = {"crunchyroll": "Crunchyroll", "hidive": "HIDIVE", "netflix": "Netflix",
            "hulu": "Hulu", "amazon": "Prime Video", "disney": "Disney+"}


class SourceError(Exception):
    """A source could not be read, or no longer looks the way this script expects."""


# ---------------------------------------------------------------- fetching

_last = {}


def fetch(url, data=None, gap=1.0, timeout=40):
    """GET (or POST JSON) politely: one request a second per host, two retries."""
    host = urllib.parse.urlsplit(url).netloc
    headers = {"User-Agent": UA}
    if data is not None:
        data = json.dumps(data).encode()
        headers.update({"Content-Type": "application/json", "Accept": "application/json"})
    err = None
    for attempt in range(3):
        wait = _last.get(host, 0) + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.monotonic()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers),
                                        timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
            time.sleep(min(int(e.headers.get("Retry-After") or 5 * (attempt + 1)), 65))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = str(getattr(e, "reason", e))
            time.sleep(2 * (attempt + 1))
    raise SourceError(f"{host} did not answer ({err})")


# ---------------------------------------------------------------- the calendar


def load_calendar(folder="."):
    """Every show in every year's workbook, one entry per title.

    A run that crosses New Year is in two workbooks; each side of Jan 1 comes from that
    side's, the same rule the pages follow (CLAUDE.md §7)."""
    books = {}
    for p in sorted(Path(folder).glob("anime-calendar-data*.xlsx")):
        if bc.BOOK_RE.match(p.name):
            books[bc.workbook_year(p.name)] = bc.read_rows(p)
    if not books:
        sys.exit(f"no workbooks in {folder}")
    shows = {}
    for year in sorted(books):
        later = {r["Title"] for r in books.get(year + 1, [])}
        for r in books[year]:
            s = shows.setdefault(r["Title"], {
                "title": r["Title"], "rel": [], "ids": {}, "years": [], "undated": [],
                "platform": "", "observed": False, "episodes": None})
            w = bc.parse_when(r, year)
            jan1 = datetime.date(year, 1, 1)
            nxt = datetime.date(year + 1, 1, 1)
            s["rel"] += [x for x in bc.releases(r, year)
                         if x["day"] >= jan1 and (x["day"] < nxt or r["Title"] not in later)]
            s["years"].append(year)
            s["platform"] = ", ".join([r["Platform"], *bc.also_on(r)])
            s["observed"] = bc.yes(r["Time confirmed"])
            if w["kind"] in ("undated", "unparsed"):
                s["undated"].append((year, r["Schedule"]))
            mid = bc.anilist_id(r)
            if mid:
                s["ids"][int(mid)] = year
            eps = bc.episodes_of(r)
            if eps and w["kind"] not in ("undated", "unparsed"):
                s["episodes"] = (bc.first_episode(r) or 1) - 1 + eps
    for s in shows.values():
        s["rel"].sort(key=lambda x: (x["day"], x["a"]))
    return shows


def et(when):
    return when.astimezone(ET)


def clock(when):
    return bc.fmt_time(et(when))


def day(d):
    if isinstance(d, datetime.datetime):
        d = et(d).date()
    return f"{bc.WD[d.weekday()]} {bc.MNAME[d.month - 1]} {d.day}"


def rel_day(x):
    return et(x["utc"]).date() if x["utc"] else x["day"]


def ep(a, b=None):
    return bc.ep_label(a, b or a) if a else "an episode"


# ---------------------------------------------------------------- AnimeSchedule

_BLOCK = re.compile(r"(?=<div data-show-id=)")


def parse_timetable(page):
    """The entries of one /sub timetable page."""
    out = []
    for b in _BLOCK.split(page)[1:]:
        g = lambda pat: (re.search(pat, b, re.S) or [None, ""])[1]
        when, cls = g(r'<time datetime="([^"]+)"'), g(r'class="timetable-column-show([^"]*)"')
        route = g(r'data-route="([^"]+)"')
        if not route or not when:
            continue
        m = re.match(r"\s*Ep\s*(\d+)(?:\s*-\s*(\d+))?\s*(F?)", g(r'class="show-episode">([^<]*)<'))
        lo, hi, final = (int(m[1]), int(m[2] or m[1]), bool(m[3])) if m else (0, 0, False)
        state = "break" if "delayed-air" in cls else "projected" if "unaired" in cls else "aired"
        out.append({
            "route": route, "title": html.unescape(g(r'class="show-title-bar[^"]*">([^<]*)<')).strip(),
            "lo": lo, "hi": hi, "final": final, "state": state,
            "note": html.unescape(g(r'class="show-delay-bar[^"]*">([^<]*)<')).strip(),
            "when": datetime.datetime.fromisoformat(when).astimezone(UTC),
            "on": sorted({PLATFORM[k] for k in re.findall(r'data-platform="([^"]+)"', b) if k in PLATFORM}),
            "off": sorted({k for k in re.findall(r'data-platform="([^"]+)"', b) if k not in PLATFORM}),
        })
    return out


def parse_show_page(page):
    m = re.search(r'href="(?:https?:)?//anilist\.co/anime/(\d+)', page)
    return int(m[1]) if m else None


def load_routes(folder="."):
    p = Path(folder) / ROUTES_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_routes(routes, folder="."):
    lines = [f"  {json.dumps(k)}: {json.dumps(routes[k], ensure_ascii=False)}" for k in sorted(routes)]
    (Path(folder) / ROUTES_FILE).write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


def match_route(e, route, shows):
    """The calendar show an AnimeSchedule entry belongs to, or None."""
    if route.get("row"):
        return shows.get(route["row"])
    hits = [s for s in shows.values() if route.get("anilist") in s["ids"]] if route.get("anilist") else []
    if not hits:
        want = norm(e["title"])
        hits = [s for s in shows.values() if norm(s["title"]) == want]
    # Two rows can share an ID (a season split into parts): take the one on air nearest.
    gap = lambda s: min((abs((rel_day(x) - et(e["when"]).date()).days) for x in s["rel"]), default=9999)
    return min(hits, key=gap) if hits else None


def compare_entry(e, show, monday):
    """[(kind, text)] for one timetable entry against the calendar's releases."""
    rel = show["rel"]
    sunday = monday + datetime.timedelta(days=6)
    if e["state"] == "break":
        on = [x for x in rel if monday <= rel_day(x) <= sunday]
        return [("break", f"{e['note'] or 'delayed'} the week of {day(monday)}, but the calendar "
                 f"shows {ep(x['a'], x['b'])} on {day(rel_day(x))}") for x in on[:1]]
    noon = lambda x: x["utc"] or datetime.datetime.combine(x["day"], datetime.time(12), ET)
    near = [x for x in rel if abs(noon(x) - e["when"]) <= NEAR]
    label = ep(e["lo"], e["hi"])
    if not near:
        same = [x for x in rel if x["a"] and x["a"] <= e["hi"] and x["b"] >= e["lo"]]
        if same:
            return [("day", f"{label} on {day(e['when'])}, {clock(e['when'])}; "
                     f"the calendar has it on {day(rel_day(same[0]))}")]
        last = f"; its last release there is {day(rel_day(rel[-1]))}" if rel else ""
        return [("missing", f"{label} on {day(e['when'])}, {clock(e['when'])}; "
                 f"the calendar shows nothing that week{last}")]
    x = min(near, key=lambda x: abs(noon(x) - e["when"]))
    out = []
    if not x["utc"]:
        out.append(("time", f"{clock(e['when'])} on {day(e['when'])}; the calendar has no time"))
    elif abs(x["utc"] - e["when"]) >= datetime.timedelta(minutes=MINUTES):
        kind = "time" if day(e["when"]) == day(x["utc"]) else "day"
        out.append((kind, f"{clock(e['when'])} on {day(e['when'])}; the calendar has "
                    f"{clock(x['utc'])}" + ("" if kind == "time" else f" on {day(x['utc'])}")))
    if x["a"] and e["lo"] and (x["a"], x["b"]) != (e["lo"], e["hi"]):
        out.append(("episode", f"{label} on {day(e['when'])}; the calendar numbers it {ep(x['a'], x['b'])}"))
    ends = bool(x["flags"] & bc.F_FINALE)
    if e["final"] and not ends:
        more = [y for y in rel if y["day"] > x["day"]]
        if more:
            out.append(("finale", f"{label} on {day(e['when'])} is marked as the last episode; "
                        f"the calendar runs on to {day(rel_day(more[-1]))}"))
    elif ends and not e["final"] and e["lo"]:
        out.append(("finale", f"{label} on {day(e['when'])} is not marked as the last; "
                    "the calendar ends the run there"))
    return out


def advice(kind, aired, observed):
    """What CLAUDE.md §1 says a time or day difference is worth."""
    if kind not in ("time", "day"):
        return ""
    if observed:
        return "the calendar's time was observed or first-party: don't overwrite it"
    if not aired:
        return "projection only: re-check once it airs"
    return "two aired entries agree: change it" if aired > 1 else \
        "one aired entry: note it, re-check next sweep"


def check_animeschedule(shows, today, back=2, ahead=3, folder=".", get=fetch, log=print):
    routes = load_routes(folder)
    this = today - datetime.timedelta(days=today.weekday())
    mondays = [this + datetime.timedelta(weeks=n) for n in range(-back, ahead + 1)]
    weeks = []
    for m in mondays:
        y, w, _ = m.isocalendar()
        entries = parse_timetable(get(f"{AS_SITE}sub?year={y}&week={w}").decode("utf-8", "replace"))
        if not entries:
            raise SourceError(f"no entries in AnimeSchedule's week {y}-{w}: its layout may have changed")
        sunday = m + datetime.timedelta(days=6)
        if not any(m <= et(e["when"]).date() <= sunday for e in entries):
            raise SourceError(f"AnimeSchedule's week {y}-{w} holds other dates than {m}–{sunday}")
        weeks.append((m, entries))

    new = sorted({e["route"] for _, es in weeks for e in es} - set(routes))
    for r in new:
        page = get(f"{AS_SITE}anime/{r}").decode("utf-8", "replace")
        routes[r] = {"anilist": parse_show_page(page)}
        titles = [e["title"] for _, es in weeks for e in es if e["route"] == r]
        routes[r]["title"] = titles[0]
    if new:
        save_routes(routes, folder)
        log(f"  {len(new)} new route(s) looked up and saved in {ROUTES_FILE}: commit it")

    found, unknown, unsupported, skipped, seen = {}, {}, {}, set(), {}
    for monday, entries in weeks:
        for e in entries:
            route = routes[e["route"]]
            show = match_route(e, route, shows)
            if not show:
                if route.get("skip"):
                    skipped.add(e["title"])
                else:
                    (unknown if e["on"] else unsupported).setdefault(e["route"], []).append(e)
                continue
            seen.setdefault(show["title"], set()).add(monday)
            for kind, text in compare_entry(e, show, monday):
                found.setdefault(show["title"], {}).setdefault(kind, []).append((e, text))

    # A broken join would list every show as missing and still look like a result.
    if len(unknown) > len(seen):
        raise SourceError(f"only {len(seen)} shows matched and {len(unknown)} didn't: the AniList IDs in "
                          f"{ROUTES_FILE} or the workbooks no longer line up")
    n = sum(len(es) for _, es in weeks)
    log(f"  read {n} subbed entries, {day(mondays[0])} to {day(mondays[-1] + datetime.timedelta(days=6))}; "
        f"{len(seen)} calendar shows matched")

    def lines(title):
        for kind, hits in found[title].items():
            aired = [t for e, t in hits if e["state"] != "projected"]
            tip = advice(kind, len(aired), shows[title]["observed"])
            for t in dict.fromkeys(aired or [t for _, t in hits][:1]):
                yield f"      {kind + ':':9}{t}"
            if tip:
                yield f"               → {tip}"

    evident = {t for t, k in found.items() if any(e["state"] != "projected" for h in k.values() for e, _ in h)}
    for head, group in (("DIFFERENCES backed by aired episodes or a listed break", evident),
                        ("DIFFERENCES in projections only (guesses: verify first)", set(found) - evident)):
        log(f"\n  {head}: {len(group) or 'none'}")
        for t in sorted(group):
            log(f"    {t}  [{shows[t]['platform']}]")
            for line in lines(t):
                log(line)

    log(f"\n  ON A SUPPORTED PLATFORM, NOT ON THE CALENDAR: {len(unknown) or 'none'}")
    for r, es in sorted(unknown.items()):
        e = es[0]
        log(f"    {e['title']}  [{', '.join(e['on'])}]  {ep(e['lo'], e['hi'])} on {day(e['when'])}, "
            f"{clock(e['when'])}  {AS_SITE}anime/{r}")

    # Shown on the calendar in weeks AnimeSchedule covers, but absent there. Not evidence of an
    # ending by itself (§1, §2), so past and current weeks only.
    absent = []
    for t, s in shows.items():
        gone = [x for x in s["rel"] if mondays[0] <= rel_day(x) <= today and not x["flags"] & bc.F_BATCH
                and rel_day(x) - datetime.timedelta(days=rel_day(x).weekday()) not in seen.get(t, set())]
        if gone:
            absent.append(f"{t} ({', '.join(day(rel_day(x)) for x in gone)})")
    log(f"\n  ON THE CALENDAR, NOT IN THE TIMETABLE (absence isn't evidence: check): {len(absent) or 'none'}")
    for a in sorted(absent):
        log(f"    {a}")
    if unsupported:
        log("\n  Unsupported services only: " + "; ".join(sorted(
            f"{es[0]['title']} ({', '.join(es[0]['off']) or 'no stream listed'})" for es in unsupported.values())))
    if skipped:
        log(f"  Skipped by decision ({ROUTES_FILE}): " + "; ".join(sorted(skipped)))


# ---------------------------------------------------------------- AniList

_Q_NODES = """query($ids:[Int],$from:Int,$to:Int,$page:Int){ Page(page:$page,perPage:50){
  pageInfo{hasNextPage} airingSchedules(mediaId_in:$ids,airingAt_greater:$from,airingAt_lesser:$to,sort:TIME){
  mediaId episode airingAt } } }"""
_Q_MEDIA = """query($ids:[Int],$page:Int){ Page(page:$page,perPage:50){ pageInfo{hasNextPage}
  media(id_in:$ids){ id status episodes startDate{year month day} } } }"""


def anilist_pages(query, key, get, **variables):
    out, page = [], 1
    while True:
        body = json.loads(get(ANILIST, {"query": query, "variables": {**variables, "page": page}}, 2.1))
        if body.get("errors") or not body.get("data"):
            raise SourceError(f"AniList: {body.get('errors') or 'no data'}")
        p = body["data"]["Page"]
        out += p[key]
        if not p["pageInfo"]["hasNextPage"]:
            return out
        page += 1


def compare_airings(show, nodes):
    """Findings from AniList's dated episodes [(number, datetime)] against the calendar's.

    AniList has the Japanese broadcast, so a steady offset (a stream a day later, or an early
    stream) is normal. What matters is a change of step between two episodes: a week off, or
    two episodes together, that one side has and the other doesn't. Episodes only one side
    lists prove nothing: AniList often schedules just the next few."""
    cal = {n: rel_day(x) for x in show["rel"] if x["a"] for n in range(x["a"], x["b"] + 1)}
    jp = {n: et(w).date() for n, w in nodes}
    both = sorted(set(cal) & set(jp))
    if not both:
        if cal and jp and min(jp.values()) <= max(cal.values()) and max(jp.values()) >= min(cal.values()):
            return [f"AniList numbers this period {ep(min(jp), max(jp))}; the calendar "
                    f"{ep(min(cal), max(cal))}"]
        return []
    out = []
    for m, n in zip(both, both[1:]):
        theirs, ours = (jp[n] - jp[m]).days, (cal[n] - cal[m]).days
        if n == m + 1 and abs(theirs - ours) >= 4:
            say = lambda d, one, two: (f"both on {day(one)}" if d == 0 else f"{day(one)} then {day(two)}")
            out.append(f"Ep {m} and {n}: {say(theirs, jp[m], jp[n])} in Japan; "
                       f"{say(ours, cal[m], cal[n])} on the calendar")
    off = {(cal[n] - jp[n]).days for n in both}
    if not out and (min(off) >= 5 or max(off) <= -5):
        d = min(off, key=abs)
        out.append(f"the calendar runs {abs(d)} days {'behind' if d > 0 else 'ahead of'} Japan "
                   f"(Ep {both[0]}: {day(jp[both[0]])} there, {day(cal[both[0]])} here)")
    return out


def check_anilist(shows, today, get=fetch, log=print):
    first, last = today - datetime.timedelta(days=21), today + datetime.timedelta(days=35)
    stamp = lambda d: int(datetime.datetime.combine(d, datetime.time(), ET).timestamp())
    live = {t: s for t, s in shows.items() if s["ids"] and any(first <= rel_day(x) <= last for x in s["rel"])}
    waiting = {t: s for t, s in shows.items() if s["ids"] and s["undated"] and t not in live}
    ids = sorted({i for s in [*live.values(), *waiting.values()] for i in s["ids"]})
    if not ids:
        raise SourceError("no AniList IDs in the workbooks")
    media, nodes = {}, {}
    for k in range(0, len(ids), 50):
        for m in anilist_pages(_Q_MEDIA, "media", get, ids=ids[k:k + 50]):
            media[m["id"]] = m
        for n in anilist_pages(_Q_NODES, "airingSchedules", get, ids=ids[k:k + 50], **{
                "from": stamp(first), "to": stamp(last)}):
            nodes.setdefault(n["mediaId"], []).append(
                (n["episode"], datetime.datetime.fromtimestamp(n["airingAt"], UTC)))
    if not media:
        raise SourceError("AniList returned none of the calendar's shows")
    log(f"  read {len(media)} shows, {day(first)} to {day(last)}")

    found = {}
    for t, s in live.items():
        mids = [i for i in s["ids"] if i in media]
        eps = sorted({n for i in mids for n in nodes.get(i, [])})
        notes = compare_airings(s, eps)
        one = media[mids[0]] if len(mids) == 1 else None      # several entries: counts don't compare
        ahead = [x for x in s["rel"] if rel_day(x) > today + datetime.timedelta(days=2)]
        if one and one["status"] == "FINISHED" and ahead:
            notes.append(f"AniList says it has finished; the calendar runs on to {day(rel_day(ahead[-1]))}")
        if one and one["episodes"] and s["episodes"] and one["episodes"] != s["episodes"]:
            notes.append(f"AniList counts {one['episodes']} episodes; the calendar {s['episodes']}")
        if notes:
            found[t] = notes
    log(f"\n  DIFFERENCES (AniList dates are the Japanese broadcast; future ones are projections): "
        f"{len(found) or 'none'}")
    for t in sorted(found):
        log(f"    {t}  [{shows[t]['platform']}]")
        for n in found[t]:
            log(f"      {n}")

    dated = []
    for t, s in waiting.items():
        for i in s["ids"]:
            d = (media.get(i) or {}).get("startDate") or {}
            if d.get("day") and datetime.date(d["year"], d["month"], d["day"]) >= first:
                dated.append((datetime.date(d["year"], d["month"], d["day"]), t, s["undated"][-1]))
    log(f"\n  UNDATED ON THE CALENDAR, DATED ON ANILIST (confirm on the platform or official site): "
        f"{len(dated) or 'none'}")
    for d, t, (y, sched) in sorted(dated):
        log(f"    {t}: {day(d)}, {d.year} in Japan; the calendar says {sched!r} ({y} workbook)")


# ---------------------------------------------------------------- news feeds

SIGNALS = [
    ("DELAY", r"\b(hiatus|delay(?:ed|s)?|postpone[ds]?|pushed back|rescheduled?|on (?:a )?break|"
              r"will not air|skip(?:s|ping)? a week|takes? a week off)\b"),
    ("ENDING", r"\b(final episode|finale|last episode|series finale|final season)\b"),
    ("LINEUP", r"\b(line-?up|simulcasts?|acqui\w+|licen[sc]\w+|joins|adds|will stream|streaming)\b"),
    ("DATE", r"\b(premieres?|debuts?|returns?|broadcasts?|release date|cour \d|"
             r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
             r" \d{1,2})\b"),
    ("COUNT", r"\b\d{1,3}[ -]episodes?\b"),
]
_ANIME = re.compile(r"\b(anime|cour|simulcast|donghua|ova|crunchyroll|hidive|manga|light novel)\b", re.I)
_QUALIFIER = re.compile(r"\s*(?:[-–—:]\s*)?\b(?:season|cour|part|stage|arc)\b\s*\d*\s*$", re.I)


def norm(s):
    return re.sub(r"[^0-9a-z]+", " ", str(s or "").lower().replace("’", "").replace("'", "")).strip()


def core_title(title):
    """A title without its trailing 'Season 2' / 'Part 2', as an article would write it."""
    t, prev = re.sub(r"\s*\([^)]*\)\s*$", "", str(title or "")), None
    while prev != t:
        prev, t = t, _QUALIFIER.sub("", t)
    return t


def plain(markup):
    """Readable text from an item's HTML, keeping sentence breaks."""
    s = re.sub(r"</(p|h\d|li|div|tr)>|<br\s*/?>", ". ", str(markup or ""), flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"(?:\s*\.){2,}", ".", re.sub(r"\s+", " ", s)).strip(" .")


def parse_feed(raw, source):
    """[{id, title, link, published, text, tags, source}] from RSS bytes, newest first."""
    import xml.etree.ElementTree as ElementTree
    from email.utils import parsedate_to_datetime
    try:
        root = ElementTree.fromstring(raw.lstrip(b"\xef\xbb\xbf").lstrip())
    except ElementTree.ParseError as e:
        raise SourceError(f"{source}: not a readable feed ({e})") from None
    out = []
    for it in root.iter("item"):
        get = lambda tag: (it.findtext(tag) or "").strip()
        try:
            when = parsedate_to_datetime(get("pubDate"))
        except (TypeError, ValueError):
            continue
        when = when if when.tzinfo else when.replace(tzinfo=UTC)
        body = get("{http://purl.org/rss/1.0/modules/content/}encoded") or get("description")
        out.append({"id": get("guid") or get("link"), "title": html.unescape(get("title")),
                    "link": get("link"), "published": when.astimezone(UTC), "text": plain(body),
                    "tags": [c.text or "" for c in it.findall("category")], "source": source})
    if not out:
        raise SourceError(f"{source}: the feed has no items")
    return sorted(out, key=lambda i: i["published"], reverse=True)


class Matcher:
    """Finds the calendar's titles in text, on word boundaries: a bare substring test is how
    "Mao" once matched "Maomao"."""

    def __init__(self, titles):
        self.long, self.short = [], []
        for t in titles:
            c = core_title(t)
            if len(norm(c)) >= 5:
                self.long.append((t, re.compile(r"\b" + re.escape(norm(c)) + r"\b")))
            else:                          # MAO: headline only, exact capitals
                self.short.append((t, re.compile(r"(?<!\w)" + re.escape(c) + r"(?!\w)")))

    def __call__(self, text, headline=False):
        n = norm(text)
        return [t for t, rx in self.long if rx.search(n)] + \
               [t for t, rx in self.short if headline and rx.search(text)]


def read_article(item, match):
    """Adds what an item says about the calendar: shows in the headline, shows a sentence of
    the body ties to a delay or an ending, and the headline's signals."""
    head = match(item["title"], headline=True)
    about = {}
    for s in re.split(r"(?<=[.!?])\s+", item.get("text", "")):
        hits = [k for k, rx in SIGNALS[:2] if re.search(rx, s, re.I)]
        if hits:
            for t in match(s):
                if t not in head:
                    about.setdefault(t, s[:240])
    signals = [k for k, rx in SIGNALS if re.search(rx, item["title"], re.I)]
    return {**item, "shows": head, "about": about, "signals": signals}


def key_sentences(item, limit=2):
    """The sentences of an article that name its show with a date, count or delay, or, failing
    that, any that announce a delay."""
    lines = re.split(r"(?<=[.!?])\s+", item.get("text", ""))
    names = [norm(core_title(t)) for t in item["shows"]]
    told = [x for x in lines if any(n in norm(x) for n in names) and re.search(r"\d", x)
            and any(re.search(rx, x, re.I) for k, rx in SIGNALS if k != "LINEUP")]
    told = told or [x for x in lines if re.search(SIGNALS[0][1], x, re.I)]
    return [x if len(x) <= 260 else x[:257] + "…" for x in told[:limit]]


def merge_archive(archive, items, now):
    """Add the live feed's items to the archive and note any stretch that was never seen."""
    old = {i["id"]: i for i in archive.get("items", [])}
    gaps = list(archive.get("gaps", []))
    if old and not any(i["id"] in old for i in items):
        gaps.append([max(i["published"] for i in old.values()),
                     min(i["published"] for i in items).isoformat()])
    for i in items:                        # headline and link only: the articles aren't ours to copy
        old[i["id"]] = {"id": i["id"], "title": i["title"], "link": i["link"],
                        "published": i["published"].isoformat(), "shows": i["shows"],
                        "about": sorted(i["about"]), "signals": i["signals"]}
    keep = (now - datetime.timedelta(days=ARCHIVE_DAYS)).isoformat()
    return {"feed": CR_RSS, "saved": now.isoformat(timespec="seconds"),
            "gaps": [g for g in gaps if g[1] >= keep],
            "items": sorted((i for i in old.values() if i["published"] >= keep),
                            key=lambda i: i["published"], reverse=True)}


def crunchyroll_items(since, match, get, log):
    """The live feed plus the archive, and a line saying whether that covers the period."""
    live = [read_article(i, match) for i in parse_feed(get(CR_RSS), "Crunchyroll News")]
    oldest = live[-1]["published"]
    items, seen = list(live), {i["id"] for i in live}
    if oldest <= since:
        log(f"  Crunchyroll News: {len(live)} stories live, back to {day(oldest)}: complete")
        return items
    try:
        archive = json.loads(get(CR_ARCHIVE))
    except (SourceError, ValueError) as e:
        log(f"  Crunchyroll News: live back to {day(oldest)} only. NOT COVERED before that: the archive "
            f"could not be read ({e}). Search the web for {day(since)} to {day(oldest)}")
        return items
    saved = datetime.datetime.fromisoformat(archive["saved"])
    for i in archive["items"]:
        if i["id"] not in seen:
            items.append({**i, "published": datetime.datetime.fromisoformat(i["published"]), "text": "",
                          "about": {t: "" for t in i["about"]}, "tags": [], "source": "Crunchyroll News"})
    begins = min((i["published"] for i in items), default=oldest)
    holes = [f"{day(datetime.datetime.fromisoformat(a))} to {day(datetime.datetime.fromisoformat(b))}"
             for a, b in archive.get("gaps", []) if datetime.datetime.fromisoformat(b) >= since]
    if begins > since:
        holes.insert(0, f"before {day(begins)}, when the archive starts")
    if saved < oldest:
        holes.append(f"{day(saved)} to {day(oldest)}: the daily save has stopped, see feeds.yml")
    log(f"  Crunchyroll News: {len(live)} stories live, {len(items) - len(live)} older ones from the archive "
        f"(saved {day(saved)}): " + (f"NOT COVERED {'; '.join(holes)}. Search the web for those dates"
                                     if holes else "complete"))
    return items


def wordpress_items(name, url, since, match, get, log, pages=15):
    """A WordPress feed can be paged back, so it is read until it reaches `since`."""
    items, seen = [], set()
    for p in range(1, pages + 1):
        try:
            batch = parse_feed(get(url if p == 1 else f"{url}?paged={p}"), name)
        except SourceError:
            if p == 1:
                raise
            break
        fresh = [i for i in batch if i["id"] not in seen]
        seen |= {i["id"] for i in fresh}
        items += fresh
        if not fresh or batch[-1]["published"] <= since:
            break
    reach = min(i["published"] for i in items)
    log(f"  {name}: {len(items)} stories, back to {day(reach)}: "
        + ("complete" if reach <= since else f"NOT COVERED before {day(reach)}"))
    out = []
    for i in (read_article(i, match) for i in items):
        words = " ".join([i["title"], *i["tags"]])
        if i["shows"] or i["about"] or _ANIME.search(words) or len(re.findall(r"\banime\b", i["text"], re.I)) >= 3:
            out.append(i)
    return out


def check_feeds(shows, now, days, get=fetch, log=print):
    since = now - datetime.timedelta(days=days)
    match, items, failed = Matcher(shows), [], []
    readers = [("Crunchyroll News", lambda: crunchyroll_items(since, match, get, log))]
    readers += [(n, lambda n=n, u=u: wordpress_items(n, u, since, match, get, log)) for n, u in WP_FEEDS]
    for name, read in readers:
        try:
            items += read()
        except SourceError as e:
            failed.append(str(e))
            log(f"  {name}: COULD NOT BE READ ({e})")
    items = sorted((i for i in items if i["published"] >= since), key=lambda i: i["published"], reverse=True)

    # Labelled, not filtered: a headline or sentence about a dub often dates the subtitled
    # release as well ("January 9 premiere, same-day English dub").
    def dub(text):
        return "  (DUB)" if bc.is_dub(text) else ""

    def line(i, tail=""):
        return f"    {et(i['published']):%b %d}  {i['title']}{dub(i['title'])}{tail}"

    def section(head, group, body):
        log(f"\n  {head}: {len(group) or 'none'}")
        for i in group:
            body(i)

    def full(i):
        log(line(i))
        log(f"            {', '.join(i['shows'])}" + (f"  [{', '.join(i['signals'])}]" if i["signals"] else ""))
        for s in key_sentences(i):
            log(f"            “{s}”{dub(s)}")
        log(f"            {i['link']}")

    def brief(i):
        log(line(i))
        log(f"            {i['link']}")

    if any(bc.is_dub(i["title"]) or any(map(bc.is_dub, i["about"].values())) for i in items):
        log("\n  (DUB) marks text about a dub. Dubs aren't tracked: use only what it says about the "
            "subtitled release.")
    named = [i for i in items if i["shows"]]
    section("ABOUT SHOWS ON THE CALENDAR", named, full)
    rest = [i for i in items if not i["shows"]]
    lineup = [i for i in rest if "LINEUP" in i["signals"] and _ANIME.search(i["title"] + " " + i["source"])]
    section("LINEUPS, LICENCES AND ADDITIONS", lineup, brief)
    # A year-in-review piece names dozens of shows; one or two is a lead.
    passing = [i for i in rest if i not in lineup and 0 < len(i["about"]) <= 3]

    def aside(i):
        log(line(i))
        for t, s in i["about"].items():
            log(f"            {t}" + (f": “{s}”{dub(s)}" if s else ""))
        log(f"            {i['link']}")
    section("DELAYS OR ENDINGS MENTIONED INSIDE OTHER STORIES", passing, aside)
    other = [i for i in rest if i not in lineup and i not in passing and _ANIME.search(i["title"])]
    section("OTHER ANIME HEADLINES (a title not on the calendar may belong there)", other,
            lambda i: log(line(i)))
    if failed:
        raise SourceError("; ".join(failed))


# ---------------------------------------------------------------- cli


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check the calendar against AnimeSchedule, AniList and the "
                                 "news feeds. Reports only.")
    ap.add_argument("--only", choices=["animeschedule", "anilist", "feeds"], action="append",
                    help="check just this source (repeatable)")
    ap.add_argument("--feeds", action="store_true", help="same as --only feeds")
    ap.add_argument("--days", type=int, default=21, help="how far back to read the feeds (default 21)")
    ap.add_argument("--back", type=int, default=2, help="AnimeSchedule weeks before this one (default 2)")
    ap.add_argument("--ahead", type=int, default=3, help="AnimeSchedule weeks after this one (default 3)")
    ap.add_argument("--save-feed", metavar="FILE", help="add Crunchyroll's current feed to this archive")
    ap.add_argument("--dir", default=".", help="folder with the workbooks (default: this one)")
    a = ap.parse_args(argv)

    now = datetime.datetime.now(UTC)
    today = now.astimezone(ET).date()
    shows = load_calendar(a.dir)
    if a.save_feed:
        p = Path(a.save_feed)
        match = Matcher(shows)
        items = [read_article(i, match) for i in parse_feed(fetch(CR_RSS), "Crunchyroll News")]
        old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        new = merge_archive(old, items, now)
        p.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        had = {i["id"] for i in old.get("items", [])}
        print(f"{p}: {sum(i['id'] not in had for i in new['items'])} new, {len(new['items'])} kept, "
              f"back to {new['items'][-1]['published'][:10]}, {len(new['gaps'])} gap(s)")
        return 0

    want = a.only or (["feeds"] if a.feeds else ["animeschedule", "anilist", "feeds"])
    print(f"sources.py — {now.astimezone(ET):%a %b %d, %Y, %I:%M %p} ET — {len(shows)} titles in every workbook")
    checks = {"animeschedule": ("ANIMESCHEDULE", lambda: check_animeschedule(shows, today, a.back, a.ahead, a.dir)),
              "anilist": ("ANILIST", lambda: check_anilist(shows, today)),
              "feeds": ("NEWS FEEDS", lambda: check_feeds(shows, now, a.days))}
    failed = []
    for k in checks:
        if k in want:
            name, run = checks[k]
            print(f"\n{'=' * 78}\n{name}")
            try:
                run()
            except SourceError as e:
                failed.append(name)
                print(f"\n  *** {name} WAS NOT FULLY READ: {e}")
    print(f"\n{'=' * 78}")
    print("Nothing was written to a workbook. These are leads: CLAUDE.md §1–§5 decides.")
    if failed:
        print(f"*** NOT FULLY READ: {', '.join(failed)}. Say so in the report and check by hand.")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
