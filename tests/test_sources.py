"""Tests for sources.py. No network: every page and feed here is a small synthetic one."""

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_calendar as bc  # noqa: E402
import sources as so  # noqa: E402

D = dt.date
UTC, ET = so.UTC, so.ET


def at(y, m, d, hh=12, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=ET).astimezone(UTC)


def rel(when, a=0, b=None, flags=0):
    if isinstance(when, D) and not isinstance(when, dt.datetime):
        return {"day": when, "utc": None, "a": a, "b": b or a, "flags": flags}
    return {"day": when.astimezone(ET).date(), "utc": when, "a": a, "b": b or a, "flags": flags}


def show(title="Show", releases=(), ids=None, **kw):
    return {"title": title, "rel": list(releases), "ids": ids or {}, "years": [2026], "undated": [],
            "platform": "Crunchyroll", "observed": False, "episodes": None, **kw}


def block(route="show", title="Show", when="2026-12-21T11:00-06:00", ep="Ep 12F", cls=" aired",
          platforms=("crunchyroll",), bar=""):
    links = "".join(f'<a href="//x" class="stream-link" data-platform="{p}">x</a>' for p in platforms)
    return (f'<div data-show-id="1" data-route="{route}" data-episodes="12" '
            f'class="timetable-column-show{cls}"><span class="show-delay-bar">{bar}</span>'
            f'<h2 class="show-title-bar">{title}</h2><span class="show-episode">{ep}</span>'
            f'<time datetime="{when}" class="show-air-time">x</time>'
            f'<div class="show-streams">{links}</div></div>')


def entry(**kw):
    return so.parse_timetable(block(**kw))[0]


# ---------------------------------------------------------------- AnimeSchedule


def test_timetable_entries_are_read_with_their_state_and_zone():
    a, b, c = so.parse_timetable("<style>.timetable-column-show{}</style>" + block(title="Q &amp; A") +
                                 block(ep="Ep 1-3", cls=" unaired filtered-out", platforms=("youtube", "amazon")) +
                                 block(cls=" delayed-air expanded", bar="Break"))
    assert (a["title"], a["lo"], a["hi"], a["final"], a["state"]) == ("Q & A", 12, 12, True, "aired")
    assert a["when"] == at(2026, 12, 21, 12) and a["on"] == ["Crunchyroll"]
    assert (b["lo"], b["hi"], b["final"], b["state"]) == (1, 3, False, "projected")
    assert (b["on"], b["off"]) == (["Prime Video"], ["youtube"])
    assert (c["state"], c["note"]) == ("break", "Break")


def test_compare_entry_finds_what_differs():
    mon = D(2026, 12, 21)
    kinds = lambda e, *r: [k for k, _ in so.compare_entry(e, show(releases=r), mon)]
    noon = at(2026, 12, 21, 12)
    fin = bc.F_FINALE
    assert kinds(entry(), rel(noon, 12, flags=fin)) == []
    assert kinds(entry(when="2026-12-21T11:04-06:00"), rel(noon, 12, flags=fin)) == []       # noise
    assert kinds(entry(when="2026-12-21T11:10-06:00"), rel(noon, 12, flags=fin)) == ["time"]
    assert kinds(entry(when="2026-12-22T11:00-06:00"), rel(noon, 12, flags=fin)) == ["day"]
    assert kinds(entry(ep="Ep 12"), rel(noon, 11)) == ["episode"]
    assert kinds(entry(ep="Ep 12"), rel(D(2026, 12, 21), 12)) == ["time"]                    # TBA time
    assert kinds(entry(), rel(noon, 12), rel(at(2026, 12, 28), 13)) == ["finale"]
    assert kinds(entry(ep="Ep 12"), rel(noon, 12, flags=fin)) == ["finale"]
    assert kinds(entry(ep="Ep 5"), rel(at(2026, 12, 1), 5)) == ["day"]
    assert kinds(entry(ep="Ep 5"), rel(at(2026, 10, 1), 1)) == ["missing"]


def test_a_listed_break_matters_only_if_the_calendar_has_an_episode_that_week():
    e = entry(cls=" delayed-air", bar="Break")
    assert so.compare_entry(e, show(releases=[rel(at(2026, 12, 14), 11)]), D(2026, 12, 21)) == []
    (kind, text), = so.compare_entry(e, show(releases=[rel(at(2026, 12, 26), 12)]), D(2026, 12, 21))
    assert kind == "break" and "Ep 12 on Sat Dec 26" in text


def test_advice_follows_the_rules_for_aired_entries_and_observed_times():
    assert "change it" in so.advice("time", 2, False)
    assert "next sweep" in so.advice("time", 1, False)
    assert "projection" in so.advice("time", 0, False)
    assert "don't overwrite" in so.advice("day", 2, True)
    assert so.advice("finale", 2, True) == ""


def book(tmp_path, *rows):
    from openpyxl import Workbook
    head = bc.REQUIRED_COLS + [c for c in bc.OPTIONAL_COLS if c not in bc.REQUIRED_COLS]
    wb = Workbook()
    wb.active.title = "Shows"
    wb.active.append(head)
    for r in rows:
        wb.active.append([{"Platform": "Crunchyroll", "Time (ET)": "1:00 PM", **r}.get(c) for c in head])
    wb.save(tmp_path / "anime-calendar-data.xlsx")


def as_server(weeks, pages):
    asked = []

    def get(url, *_):
        asked.append(url)
        if "/anime/" in url:
            return pages[url.rsplit("/", 1)[1]].encode()
        return weeks[url.rsplit("=", 1)[1]].encode()
    get.asked = asked
    return get


def test_shows_are_matched_by_anilist_id_and_routes_are_remembered(tmp_path):
    # The workbook stores IDs as text; matching them against numbers once left 58 of 68 shows out.
    book(tmp_path, {"Title": "English Title", "Schedule": "Mon · Dec 14", "Episodes": 6, "AniList ID": "77"},
         {"Title": "Decided", "Schedule": "Mon · Dec 14", "Episodes": 6})
    (tmp_path / so.ROUTES_FILE).write_text(json.dumps(
        {"by-hand": {"anilist": 5, "title": "x", "row": "Decided"},
         "not-ours": {"anilist": 6, "title": "y", "skip": "Asia only"}}))
    romaji = block(route="romaji", title="Romaji Title", ep="Ep 2", when="2026-12-21T11:00-06:00")
    weeks = {"52": romaji + block(route="by-hand", ep="Ep 2", when="2026-12-21T12:30-06:00")
             + block(route="not-ours", title="Not Ours") + block(route="new", title="Brand New", ep="Ep 1")}
    get = as_server(weeks, {"romaji": '<a href="//anilist.co/anime/77/x">', "new": "no link"})
    out = []
    shows = so.load_calendar(tmp_path)
    so.check_animeschedule(shows, D(2026, 12, 23), 0, 0, tmp_path, get, out.append)
    text = "\n".join(out)
    assert "2 calendar shows matched" in text and "Skipped by decision (routes.json): Not Ours" in text
    assert "NOT ON THE CALENDAR: 1" in text and "Brand New" in text
    assert "1:30 PM on Mon Dec 21; the calendar has 12:00 PM" in text          # Decided's time
    saved = json.loads((tmp_path / so.ROUTES_FILE).read_text())
    assert saved["romaji"]["anilist"] == 77 and saved["by-hand"]["row"] == "Decided"
    asked = len(get.asked)
    so.check_animeschedule(shows, D(2026, 12, 23), 0, 0, tmp_path, get, out.append)
    assert len(get.asked) == asked + 1                         # only the timetable: no show pages again


def test_a_page_it_cannot_read_is_a_failure_not_a_clean_result(tmp_path):
    book(tmp_path, {"Title": "A", "Schedule": "Mon · Dec 14", "Episodes": 6})
    shows, today = so.load_calendar(tmp_path), D(2026, 12, 23)
    run = lambda week, pages=None: so.check_animeschedule(
        shows, today, 0, 0, tmp_path, as_server({"52": week}, pages or {}), lambda *_: None)
    with pytest.raises(so.SourceError, match="layout"):
        run("<html>redesigned</html>")
    with pytest.raises(so.SourceError, match="other dates"):
        run(block(when="2026-11-02T11:00-06:00"))
    with pytest.raises(so.SourceError, match="no longer line up"):
        run(block(route="b", title="B"), {"b": ""})


def test_a_run_crossing_new_year_is_read_from_both_workbooks():
    shows = so.load_calendar(Path(bc.__file__).parent)
    assert len(shows) > 200
    for s in shows.values():
        days = [(x["day"], x["a"]) for x in s["rel"]]
        assert days == sorted(days)
        assert all(isinstance(i, int) for i in s["ids"])
        numbered = [x["a"] for x in s["rel"] if x["a"]]
        assert len(numbered) == len(set(numbered)), s["title"]      # no episode counted twice


# ---------------------------------------------------------------- AniList


def test_airings_flag_a_change_of_step_not_a_steady_offset():
    weekly = show(releases=[rel(at(2026, 12, 4 + 7 * i), 10 + i) for i in range(4)])
    jp = lambda *days: [(10 + i, at(2026, 12, d)) for i, d in enumerate(days)]
    assert so.compare_airings(weekly, jp(3, 10, 17, 24)) == []             # broadcast a day earlier
    assert so.compare_airings(weekly, jp(3, 10)) == []                     # AniList stops early
    (off,), (two,) = so.compare_airings(weekly, jp(4, 11, 25)), so.compare_airings(weekly, jp(4, 4, 11))
    assert "Ep 11 and 12: Fri Dec 11 then Fri Dec 25 in Japan" in off
    assert "both on Fri Dec 4 in Japan" in two
    late = show(releases=[rel(at(2026, 12, 18), 10), rel(at(2026, 12, 25), 11)])
    assert "14 days behind Japan" in so.compare_airings(late, jp(4, 11))[0]


# ---------------------------------------------------------------- feeds


def rss(*items):
    body = "".join(
        f"<item><title>{t}</title><link>https://n.test/{i}</link><guid>{i}</guid>"
        f"<pubDate>{d:%a, %d %b %Y %H:%M:%S} +0000</pubDate><description>{x}</description></item>"
        for i, t, d, x in items)
    return f"\n<rss><channel>{body}</channel></rss>".encode()


NOW = dt.datetime(2026, 12, 30, 18, tzinfo=UTC)
ago = lambda n: NOW - dt.timedelta(days=n)


def test_titles_match_on_words_and_ignore_season_suffixes():
    m = so.Matcher(["MAO", "Blue Box Season 2", "I’m Here"])
    assert m("Blue Box Season 3 Anime Announced", headline=True) == ["Blue Box Season 2"]
    assert m("Maomao Returns", headline=True) == [] and m("MAO Ends", headline=True) == ["MAO"]
    assert m("the word MAO in a story") == [] and m("Im Here Too") == ["I’m Here"]


def test_an_article_is_tied_to_a_show_only_by_the_sentence_that_names_it():
    item = {"title": "Weekly News", "text": "Blue Box looks great. Another show is delayed. "
            "Red River will go on hiatus."}
    got = so.read_article(item, so.Matcher(["Blue Box", "Red River"]))
    assert list(got["about"]) == ["Red River"]


def test_archive_keeps_headlines_drops_old_ones_and_records_gaps():
    m = so.Matcher(["Blue Box"])
    read = lambda *i: [so.read_article(x, m) for x in so.parse_feed(rss(*i), "t")]
    one = so.merge_archive({}, read(("a", "Blue Box Delayed", ago(5), "body"), ("old", "x", ago(200), "")), ago(5))
    assert [i["id"] for i in one["items"]] == ["a"] and "text" not in one["items"][0]
    assert one["items"][0]["shows"] == ["Blue Box"] and one["items"][0]["signals"] == ["DELAY"]
    two = so.merge_archive(one, read(("a", "Blue Box Delayed", ago(5), ""), ("b", "y", ago(1), "")), ago(1))
    assert [i["id"] for i in two["items"]] == ["b", "a"] and two["gaps"] == []
    three = so.merge_archive(two, read(("c", "z", NOW, "")), NOW)
    assert len(three["gaps"]) == 1                      # nothing shared with last time: some were missed


def crunchyroll(archive, days=14):
    live = rss(("new", "Blue Box Returns January 9", ago(1), ""), ("edge", "x", ago(4), ""))

    def get(url, *_):
        if url == so.CR_RSS:
            return live
        if archive is None:
            raise so.SourceError("HTTP 404")
        return json.dumps(archive).encode()
    out = []
    items = so.crunchyroll_items(ago(days), so.Matcher(["Blue Box"]), get, out.append)
    return {i["id"] for i in items}, out[0]


def test_stories_that_left_the_feed_come_from_the_archive_and_holes_are_said_aloud():
    old = lambda i, n: {"id": i, "title": i, "link": "", "published": ago(n).isoformat(),
                        "shows": [], "about": [], "signals": []}
    full = {"saved": ago(1).isoformat(), "gaps": [], "items": [old("edge", 4), old("mid", 9), old("far", 20)]}
    ids, line = crunchyroll(full)
    assert ids == {"new", "edge", "mid", "far"} and line.endswith("complete")
    assert "complete" in crunchyroll(None, days=3)[1]                    # the live feed is enough
    assert "NOT COVERED" in crunchyroll(None)[1]
    assert "when the archive starts" in crunchyroll({**full, "items": full["items"][:2]})[1]
    assert "daily save has stopped" in crunchyroll({**full, "saved": ago(8).isoformat()})[1]
    assert "NOT COVERED" in crunchyroll({**full, "gaps": [[ago(12).isoformat(), ago(10).isoformat()]]})[1]


def test_wordpress_feeds_are_paged_back_to_the_start_of_the_period():
    pages = [rss(("a", "New Anime Announced", ago(1), "")), rss(("b", "A Sitcom", ago(6), "")),
             rss(("c", "Anime Returns", ago(11), "")), rss(("d", "Too Far", ago(20), ""))]
    asked = []

    def get(url, *_):
        asked.append(url)
        return pages[len(asked) - 1]
    out = []
    items = so.wordpress_items("Site", "https://w.test/feed/", ago(10), so.Matcher([]), get, out.append)
    assert [i["id"] for i in items] == ["a", "c"] and len(asked) == 3
    assert asked[1].endswith("?paged=2") and out[0].endswith("complete")


def test_one_feed_failing_does_not_hide_the_others():
    def get(url, *_):
        if url == so.CR_RSS:
            raise so.SourceError("down")
        return rss(("a", "Blue Box Joins Netflix", ago(1), ""), ("b", "x", ago(30), ""))
    out = []
    with pytest.raises(so.SourceError, match="down"):
        so.check_feeds({"Blue Box": show("Blue Box")}, NOW, 9, get, out.append)
    assert any("COULD NOT BE READ" in x for x in out) and any("Blue Box Joins Netflix" in x for x in out)


def test_dub_stories_are_labelled_and_never_hidden():
    titles = ["Blue Box Season 2 Anime Reveals January 9 Premiere, Same-Day English Dub",
              "Blue Box Season 2 Delayed, English Dub Also Affected",
              "Crunchyroll Reveals Winter 2027 English Dub Lineup"]
    def get(url, data=None):
        if url == so.CR_ARCHIVE:
            return b'{"items": []}'
        if "crunchyrollsvc" not in url:
            return rss(("z", "x", ago(1), ""), ("y", "x", ago(30), ""))
        return rss(*[(t, t, ago(1), "") for t in titles], ("d", "x", ago(30), ""),
                   ("w", "Weekly News", ago(2), "The Blue Box finale airs March 27, and the English dub follows."))
    out = []
    so.check_feeds({"Blue Box": show("Blue Box")}, NOW, 9, get, out.append)
    text = "\n".join(out)
    for t in titles:
        assert t + "  (DUB)" in text, t
    assert "[DATE]" in text and "[DELAY]" in text       # still leads, with their signals
    assert "the English dub follows”  (DUB)" in text         # the subtitled finale's date is kept
    assert "Dubs aren't tracked" in text
