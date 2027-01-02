"""Unit tests for build_calendar.py's schedule model, validation and rendering.

Run with:  python3 -m pytest -q
These use synthetic rows, so they don't break when the sheet's data changes. Checks that
depend on the live data (a specific show on a specific day) belong in verify.js.
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build_calendar as bc  # noqa: E402

Y = 2026
D = dt.date
UTC = dt.timezone.utc


def row(**kw):
    """A sheet row with every column present, overridden by keyword (spaces as underscores)."""
    r = {k: "" for k in bc.REQUIRED_COLS + bc.OPTIONAL_COLS}
    r.update({"Title": "Test Show", "Platform": "Crunchyroll", "Schedule": "Fri · Oct 2",
              "Time (ET)": "11:00 AM", "Type / Studio": "New series · Studio X",
              "Last Checked": "2026-11-06"})
    alias = {"Time_ET": "Time (ET)", "US_anchored": "US-anchored", "Multi_day": "Multi-day"}
    for k, v in kw.items():
        key = alias.get(k, k.replace("__", " / ").replace("_", " "))
        assert key in r, f"unknown column {key}"
        r[key] = v
    return r


def rel(r, **kw):
    return bc.releases(r, Y, **kw)


def flags(x):
    return {n for n, b in [("premiere", bc.F_PREMIERE), ("finale", bc.F_FINALE),
                           ("est", bc.F_EST), ("batch", bc.F_BATCH), ("returns", bc.F_RETURN),
                           ("film", bc.F_FILM), ("extra", bc.F_EXTRA)] if x["flags"] & b}


# ---------------------------------------------------------------- weekly runs

def test_default_run_is_twelve_weeks_with_likely_finale():
    out = rel(row())
    assert len(out) == 12
    assert out[0]["day"] == D(Y, 10, 2) and out[-1]["day"] == D(Y, 12, 18)
    assert [x["a"] for x in out] == list(range(1, 13))
    assert flags(out[0]) == {"premiere"}
    assert flags(out[-1]) == {"finale", "est"}


def test_confirmed_count_ends_without_estimate_flag():
    out = rel(row(Episodes=10, Count_confirmed="yes"))
    assert len(out) == 10
    assert flags(out[-1]) == {"finale"}


def test_skip_date_pushes_the_finale_a_week():
    out = rel(row(Episodes=12, Skip_dates="2026-10-30"))
    days = [x["day"] for x in out]
    assert D(Y, 10, 30) not in days
    assert out[-1]["day"] == D(Y, 12, 25) and out[-1]["a"] == 12
    assert out[4]["day"] == D(Y, 11, 6) and out[4]["a"] == 5   # numbering continues


def test_extra_date_is_an_early_premiere_counted_in_the_total():
    out = rel(row(Episodes=12, Extra_dates="2026-09-27"))
    assert out[0]["day"] == D(Y, 9, 27) and "extra" in flags(out[0]) and "premiere" in flags(out[0])
    assert len(out) == 12 and out[-1]["day"] == D(Y, 12, 11)


def test_double_episode_date_covers_two_episodes():
    out = rel(row(Episodes=12, Double_dates="2026-10-02"))
    assert (out[0]["a"], out[0]["b"]) == (1, 2)
    assert (out[1]["a"], out[1]["b"]) == (3, 3)
    assert len(out) == 11 and out[-1]["b"] == 12


def test_double_date_with_count_posts_a_backlog():
    # A mid-season pickup posting episodes 1-6 at once (Suikoden: The Anime, Nov 10).
    out = rel(row(Schedule="Tue · Nov 10", Episodes=10, Count_confirmed="yes",
                  Double_dates="2026-11-10:6"))
    assert (out[0]["day"], out[0]["a"], out[0]["b"]) == (D(Y, 11, 10), 1, 6)
    assert (out[1]["day"], out[1]["a"], out[1]["b"]) == (D(Y, 11, 17), 7, 7)
    assert len(out) == 5 and out[-1]["b"] == 10 and out[-1]["day"] == D(Y, 12, 8)


def test_parse_multi_reads_bare_and_counted_dates():
    assert bc.parse_multi("2026-10-03, 2026-11-10:6") == {"2026-10-03": 2, "2026-11-10": 6}
    assert bc.parse_multi("2026-11-10 x 4; 2026-12-01") == {"2026-11-10": 4, "2026-12-01": 2}
    assert bc.parse_multi(dt.datetime(2026, 10, 3)) == {"2026-10-03": 2}
    assert bc.parse_multi("2026-10-03:1, nonsense") == {}      # 1 is not a double; junk dropped
    assert bc.parse_multi("") == {} and bc.parse_multi(None) == {}


def test_explicit_end_overrides_the_count():
    out = rel(row(Episodes=24, Explicit_end="2026-11-13"))
    assert out[-1]["day"] == D(Y, 11, 13)
    assert flags(out[-1]) == {"finale"}


def test_multi_day_cadence():
    r = row(Schedule="Tue & Fri", Multi_day="Tue, Fri", Start_ISO="2026-07-03",
            Episodes=6, Count_confirmed="yes")
    days = [x["day"] for x in rel(r)]
    assert days == [D(Y, 7, 3), D(Y, 7, 7), D(Y, 7, 10), D(Y, 7, 14), D(Y, 7, 17), D(Y, 7, 21)]


def test_multi_day_without_count_runs_to_explicit_end():
    r = row(Schedule="Tue & Fri", Multi_day="Tue, Fri", Start_ISO="2026-07-03",
            Explicit_end="2026-07-14")
    assert [x["day"] for x in rel(r)][-1] == D(Y, 7, 14)


# ---------------------------------------------------------------- one-off and batch drops

def test_all_at_once_is_a_batch_even_without_a_count():
    out = rel(row(Schedule="All at once · Nov 26", Time_ET="3:00 AM", US_anchored="yes"))
    assert len(out) == 1 and flags(out[0]) == {"batch"}


def test_released_single_episode_is_not_a_batch():
    out = rel(row(Schedule="Released Jun 19", Episodes=1))
    assert len(out) == 1 and flags(out[0]) == set()


def test_film_is_a_single_release():
    out = rel(row(Schedule="Fri · Oct 16", Type__Studio="Film · Studio X"))
    assert len(out) == 1 and flags(out[0]) == {"film"}
    assert len(rel(row(Schedule="Fri · Oct 16", Type__Studio="Feature film · bones film"))) == 1


def test_a_studio_called_film_is_not_a_film():
    # Dec 31: three weekly shows from "BENTEN Film", "MAHO FILM" and "bones film" stopped after one episode.
    for kind in ("New series (manga) · BENTEN Film", "New series (light novel) · MAHO FILM", "Sequel (S2) · bones film"):
        out = rel(row(Schedule="Fri · Oct 16", Type__Studio=kind))
        assert len(out) == bc.DEFAULT_EPISODES and "film" not in flags(out[0]), kind


def test_a_dub_is_told_from_the_audio_a_subtitled_release_carries():
    for s in ("English Dub", "SimulDub", "Dubs", "dubbed in Spanish", "Same-Day English Dub"):
        assert bc.is_dub(s), s
    for s in ("Donghua (Japanese dub)", "Donghua (Japanese-dubbed)", "Chinese Dub", "Mandarin dub",
              "The Anime Dubbed “Best of the Year”", "Dublin Nights", "Subtitled", "", None):
        assert not bc.is_dub(s), s


# ---------------------------------------------------------------- carryovers and numbering

def test_carryover_weekly_is_unnumbered_and_stops_at_its_end():
    r = row(Schedule="Saturdays", Carryover="yes", Type__Studio="Continuing series · TMS",
            Explicit_end="2026-09-26")
    out = rel(r, win_start=D(Y, 6, 15))
    assert out[0]["day"] == D(Y, 6, 20)
    assert all(x["a"] == 0 for x in out)
    assert out[-1]["day"] == D(Y, 9, 26) and "finale" in flags(out[-1])


def test_open_carryover_runs_to_the_horizon():
    r = row(Schedule="Sundays", Carryover="yes")
    out = rel(r, win_start=D(Y, 6, 15), horizon=D(Y, 8, 1))
    assert out[-1]["day"] == D(Y, 7, 26) and not flags(out[-1])


@pytest.mark.parametrize("kind", ["Sequel (Part 2) · Studio", "Continuing cour (sports) · S",
                                  "Sequel (Cour 2) · S", "Sequel (final part) · S"])
def test_second_half_of_a_season_hides_episode_numbers(kind):
    out = rel(row(Type__Studio=kind))
    assert all(x["a"] == 0 for x in out)
    assert "returns" in flags(out[0]) and "premiere" not in flags(out[0])


def test_first_episode_restores_numbering_for_a_second_half():
    out = rel(row(Type__Studio="Sequel (Part 2) · S", First_episode=13, Episodes=12))
    assert out[0]["a"] == 13 and out[-1]["a"] == 24
    assert "returns" in flags(out[0])


def test_sequel_season_is_numbered_from_one():
    out = rel(row(Type__Studio="Sequel (S2) · S"))
    assert out[0]["a"] == 1 and "premiere" in flags(out[0])


# ---------------------------------------------------------------- time zones

def test_unanchored_release_follows_japan_across_dst():
    """Stored times are EDT references; an unanchored row is a fixed UTC instant."""
    out = rel(row(Time_ET="12:00 PM"))
    before = next(x for x in out if x["day"] == D(Y, 10, 30))
    after = next(x for x in out if x["day"] == D(Y, 11, 6))
    assert before["utc"].time() == after["utc"].time() == dt.time(16, 0)
    assert after["utc"].astimezone(bc.ET).hour == 11        # 11:00 AM EST


def test_us_anchored_release_keeps_its_wall_clock():
    out = rel(row(Time_ET="7:00 AM", US_anchored="yes"))
    before = next(x for x in out if x["day"] == D(Y, 10, 30))
    after = next(x for x in out if x["day"] == D(Y, 11, 6))
    assert before["utc"].hour == 11 and after["utc"].hour == 12
    assert before["utc"].astimezone(bc.ET).hour == after["utc"].astimezone(bc.ET).hour == 7


def test_midnight_release_after_dst_lands_on_the_previous_evening():
    """12:00 AM EDT reference on a Friday is 11:00 PM EST Thursday once clocks fall back."""
    out = rel(row(Schedule="Fri · Nov 6", Time_ET="12:00 AM"))
    et = out[0]["utc"].astimezone(bc.ET)
    assert (et.date(), et.hour) == (D(Y, 11, 5), 23)


def test_time_tba_has_no_instant():
    out = rel(row(Time_ET=""))
    assert all(x["utc"] is None for x in out)


def test_static_week_places_releases_on_their_eastern_date():
    rows = [row(Schedule="Fri · Nov 6", Time_ET="12:00 AM", Episodes=1)]
    payload = bc.build_payload(rows, Y, D(Y, 11, 6))
    _, count, html = bc.static_week(payload, D(Y, 11, 6))
    assert count == 1
    thu = re.search(r'data-day="2026-11-05".*?</section>', html, re.S).group(0)
    assert "Test Show" in thu and "11:00 PM" in thu


# ---------------------------------------------------------------- parsing helpers

def test_parse_time():
    assert bc.parse_time("9:30 AM") == (9, 30)
    assert bc.parse_time("12:00 AM") == (0, 0)
    assert bc.parse_time("12:15 PM") == (12, 15)
    assert bc.parse_time("") is None and bc.parse_time("noon") is None


def test_split_type_and_genres():
    assert bc.split_type("New series · J.C.STAFF") == ("New series", "J.C.STAFF")
    assert bc.split_type("Sequel (S3) · donghua · LAN Studio") == ("Sequel (S3), donghua", "LAN Studio")
    assert bc.split_type("New series") == ("New series", None)
    assert bc.genre_list("Action · Sci-Fi · Super Power") == "Action, Sci-Fi, Super Power"
    assert bc.genre_list("") is None


def test_parse_when_kinds():
    assert bc.parse_when(row(Schedule="Saturdays"), Y)["kind"] == "weekly"
    assert bc.parse_when(row(Schedule="Fall 2026"), Y)["kind"] == "undated"
    assert bc.parse_when(row(Schedule="Released Jun 19"), Y)["kind"] == "once"
    assert bc.parse_when(row(Schedule="sometime"), Y)["kind"] == "unparsed"


def test_season_label():
    rows = [row(Title=f"S{i}", Schedule="Wed · Jul 8") for i in range(5)]
    rows += [row(Title=f"F{i}", Schedule="Fri · Oct 2") for i in range(5)]
    assert bc.season_label(rows, Y) == "Summer & Fall 2026"


# ---------------------------------------------------------------- validation

def errors_of(rows):
    return bc.validate(rows, Y)[0]


def warnings_of(rows):
    return bc.validate(rows, Y)[1]


def test_valid_row_passes():
    assert errors_of([row()]) == []


@pytest.mark.parametrize("kw, needle", [
    ({"Platform": "Continuing"}, "retired"),
    ({"Title": "Blue Box Season 2 (English Dub)"}, "dubs are not tracked"),
    ({"Type / Studio": "Sequel (dubbed) · Studio X"}, "dubs are not tracked"),
    ({"Platform": "YouTube"}, "unknown platform"),
    ({"Also_on": "TBA"}, "Also on"),
    ({"Time_ET": "11am"}, "Time (ET)"),
    ({"Schedule": "soonish"}, "not understood"),
    ({"Episodes": "0"}, "positive whole number"),
    ({"Skip_dates": "next week"}, "could not be read"),
    ({"Explicit_end": "soon"}, "not a date"),
])
def test_validation_errors(kw, needle):
    errs = errors_of([row(**kw)])
    assert any(needle in e for e in errs), errs


def test_duplicate_titles_are_an_error():
    assert any("duplicate" in e for e in errors_of([row(), row()]))


def test_long_run_without_end_warns():
    assert any("Explicit end" in w for w in warnings_of([row(Episodes=24)]))
    assert not any("Explicit end" in w for w in warnings_of([row(Episodes=24, Caveat__likely="2 cours, continuous")]))


def test_post_dst_start_without_anchor_warns():
    ws = warnings_of([row(Schedule="Fri · Nov 6")])
    assert any("after DST ends" in w for w in ws)
    assert not any("after DST ends" in w for w in warnings_of([row(Schedule="Fri · Nov 6", US_anchored="yes")]))


def test_double_date_off_cadence_warns():
    assert any("double date" in w for w in warnings_of([row(Double_dates="2026-10-03")]))


def test_declared_weekday_mismatch_warns():
    assert any("falls on" in w for w in warnings_of([row(Schedule="Thu · Oct 2")]))


def test_formula_check_catches_shifted_references(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Shows"
    ws.append(["Title", "Last Checked", "Check Interval (days)", "Next Check Due", "Status"])
    ws.append(["Good", None, 7, "=IF(B2=\"\",\"\",B2+C2)", "=IF(D2=\"\",\"\",\"ok\")"])
    ws.append(["Shifted", None, 7, "=IF(B4=\"\",\"\",B4+C4)", "=IF(D3=\"\",\"\",\"ok\")"])
    p = tmp_path / "f.xlsx"
    wb.save(p)
    out = bc.check_formulas(p)
    assert len(out) == 1 and "Shifted" in out[0] and "row 3" in out[0]


# ---------------------------------------------------------------- rendering

def test_render_fills_every_placeholder_and_escapes_script_close():
    tpl = (ROOT / "calendar-template.html").read_text(encoding="utf-8")
    rows = [row(Synopsis="Ends with </script><b>x</b>"), row(Title="Other", Schedule="Fall 2026")]
    html, payload = bc.render(rows, tpl, Y, D(Y, 11, 6))
    for token in bc.TOKENS:
        assert token not in html
    assert "</script><b>" not in html
    m = re.search(r"const PAYLOAD = (\{.*?\});\n", html, re.S)
    data = json.loads(m.group(1))
    assert data["label"] == "Fall 2026"
    assert data["shows"][1]["w"] == "Fall 2026" and not any(a[0] == 1 for a in data["airs"])
    assert "Summer 2026 Anime Guide" not in html


def test_payload_release_encoding():
    payload = bc.build_payload([row(Time_ET=""), row(Title="Timed")], Y, D(Y, 11, 6))
    untimed = [a for a in payload["airs"] if a[0] == 0]
    timed = [a for a in payload["airs"] if a[0] == 1]
    assert isinstance(untimed[0][1], str) and untimed[0][1] == "2026-10-02"
    assert timed[0][1] == int(dt.datetime(Y, 10, 2, 15, 0, tzinfo=UTC).timestamp() * 1000)


@pytest.mark.parametrize("book", sorted(p.name for p in ROOT.glob("anime-calendar-data*.xlsx")))
def test_live_sheet_validates(book):
    """Every checked-in workbook must build: no errors, and every row on a supported platform."""
    path = ROOT / book
    rows = bc.read_rows(path)
    errs, _ = bc.validate(rows, bc.workbook_year(path))
    assert errs == []
    assert bc.check_formulas(path) == []


# ---------------------------------------------------------------- one workbook per year

def test_workbook_year_comes_from_the_file_name():
    assert bc.workbook_year("anime-calendar-data.xlsx") == 2026
    assert bc.workbook_year("some/dir/anime-calendar-data-2027.xlsx") == 2027
    assert bc.workbook_for(2027).name == "anime-calendar-data-2027.xlsx"
    assert bc.workbook_for(2026).name == "anime-calendar-data.xlsx"


def test_bare_year_is_an_undated_schedule():
    assert bc.parse_when(row(Schedule="2027"), 2027)["kind"] == "undated"
    assert bc.parse_when(row(Schedule="April 2027"), 2027)["kind"] == "undated"


def test_carryover_with_first_episode_is_numbered_without_a_tag():
    out = bc.releases(row(Schedule="Mon · Jan 4", Carryover="yes", First_episode=11, Episodes=3), 2027)
    assert [x["a"] for x in out] == [11, 12, 13]
    assert not flags(out[0]) and flags(out[-1]) == {"finale", "est"}


def test_carry_forward_restarts_a_run_at_its_first_new_year_release():
    r = row(Schedule="Mon · Oct 5", Episodes=13, Skip_dates="2026-11-02, 2026-11-23, 2027-01-11",
            Double_dates="2026-10-05")
    # Oct 5 (Ep 1–2) … with two skips, Ep 11 lands on Mon Dec 28, Ep 12 on Jan 4
    old = bc.releases(r, 2026, horizon=D(2027, 6, 1))
    first_new = next(x for x in old if x["day"] >= D(2027, 1, 1))
    upd = bc.carry_forward(r, 2027)
    assert upd["Schedule"] == f"Mon · Jan {first_new['day'].day}"
    assert upd["First episode"] == first_new["a"]
    assert upd["Episodes"] == 13 - (first_new["a"] - 1)
    assert upd["Skip dates"] == "2027-01-11" and upd["Double dates"] is None
    moved = dict(r, **upd)
    new = bc.releases(moved, 2027)
    assert [(x["day"], x["a"]) for x in new] == [(x["day"], x["a"]) for x in old if x["day"] >= D(2027, 1, 1)]


def test_carry_forward_ignores_runs_that_end_in_the_old_year():
    assert bc.carry_forward(row(Schedule="Fri · Oct 2", Episodes=12), 2027) is None
    assert bc.carry_forward(row(Schedule="Saturdays", Carryover="yes"), 2027) is None


def _year_book(path, rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "Shows"
    cols = bc.REQUIRED_COLS + [c for c in bc.OPTIONAL_COLS if c not in bc.REQUIRED_COLS]
    head = cols[:16] + ["Last Checked", "Check Interval (days)", "Next Check Due", "Status"]
    head += [c for c in cols if c not in head]
    ws.append(head)
    for i, r in enumerate(rows, start=2):
        ws.append([r.get(c) or None for c in head])
    wb.save(path)
    return head


def test_new_year_keeps_running_and_undated_rows_and_fixes_formulas(tmp_path):
    src = tmp_path / "anime-calendar-data.xlsx"
    head = _year_book(src, [
        row(Title="Ended", Schedule="Fri · Oct 2", Episodes=12),
        row(Title="Long", Schedule="Mon · Oct 5", Episodes=24),
        row(Title="Weekly", Schedule="Saturdays", Carryover="yes", Skip_dates="2026-11-28"),
        row(Title="Weekly done", Schedule="Sundays", Carryover="yes", Explicit_end="2026-09-27"),
        row(Title="Someday", Platform="TBA", Schedule="December 2026"),
    ])
    dst = bc.new_year(src, 2027, D(2026, 12, 1))
    assert dst.name == "anime-calendar-data-2027.xlsx" and src.exists()
    rows = {r["Title"]: r for r in bc.read_rows(dst)}
    assert set(rows) == {"Long", "Weekly", "Someday"}
    assert rows["Long"]["Schedule"] == "Mon · Jan 4" and rows["Long"]["First episode"] == 14
    assert rows["Long"]["Episodes"] == 11 and bc.yes(rows["Long"]["Carryover"])
    assert rows["Weekly"]["Skip dates"] == ""
    assert bc.check_formulas(dst) == []
    before = dst.read_bytes()
    bc.new_year(src, 2027, D(2026, 12, 2))           # running it again changes nothing
    assert dst.read_bytes() == before


def test_new_year_tops_up_a_workbook_that_was_started_early(tmp_path):
    src, dst = tmp_path / "anime-calendar-data.xlsx", tmp_path / "anime-calendar-data-2027.xlsx"
    _year_book(src, [row(Title="Ended", Schedule="Fri · Oct 2", Episodes=12),
                     row(Title="Long", Schedule="Mon · Oct 5", Episodes=24),
                     row(Title="Already there", Schedule="Mon · Oct 5", Episodes=24),
                     row(Title="Weekly", Schedule="Saturdays", Carryover="yes")])
    _year_book(dst, [row(Title="Announced early", Platform="TBA", Schedule="April 2027"),
                     row(Title="Already there", Schedule="Mon · Jan 11", First_episode=15, Episodes=9)])
    bc.new_year(src, 2027, D(2026, 12, 1))
    rows = {r["Title"]: r for r in bc.read_rows(dst)}
    assert list(rows) == ["Announced early", "Already there", "Long", "Weekly"]
    assert rows["Long"]["Schedule"] == "Mon · Jan 4" and rows["Long"]["First episode"] == 14
    assert rows["Already there"]["Schedule"] == "Mon · Jan 11"          # its own rows are kept
    assert "Carried over" not in rows["Already there"]["Caveat / likely"]
    assert bc.check_formulas(dst) == []


def test_static_snapshot_of_a_future_year_shows_its_first_week():
    rows = [row(Schedule="Mon · Jan 4", Carryover="yes", First_episode=11, Episodes=3)]
    payload = bc.build_payload(rows, 2027, D(2026, 12, 1))
    head, count, _ = bc.static_week(payload, D(2026, 12, 1))
    assert head == "Jan 4 – Jan 10, 2027" and count == 1


def test_carried_run_counts_episodes_through_the_series_end_and_reads_as_airing():
    rows = [row(Schedule="Mon · Jan 4", Carryover="yes", First_episode=11, Episodes=3)]
    payload = bc.build_payload(rows, 2027, D(2026, 12, 1))
    assert payload["shows"][0]["e"] == 13
    assert bc.show_status(payload, 0, D(2026, 12, 1))[0] == "airing"
    fresh = bc.build_payload([row(Schedule="Mon · Jan 4", Episodes=3)], 2027, D(2026, 12, 1))
    assert bc.show_status(fresh, 0, D(2026, 12, 1))[0] == "upcoming"


# ---------------------------------------------------------------- linking the years


def linked(year, rows, **near):
    """The payload of `year` built beside its neighbours: linked(2026, rows, y2027=[...])."""
    near = {int(k[1:]): v for k, v in near.items()}
    return bc.build_payload(rows, year, D(2026, 12, 23), None, near, [year, *near])


def on_days(payload, first, last):
    """{(ET date, title, first episode)} released between two dates."""
    out = set()
    for si, when, a, _b, _f in payload["airs"]:
        d = (dt.datetime.fromtimestamp(when / 1000, bc.ET).date() if isinstance(when, int)
             else D.fromisoformat(when))
        if first <= d <= last:
            out.add((d, payload["shows"][si]["t"], a))
    return out


OLD_YEAR = [row(Title="Crosses", Schedule="Wed · Oct 14", Episodes=13),
            row(Title="Ends Dec 30", Schedule="Wed · Oct 14", Episodes=12),
            row(Title="Ended in fall", Schedule="Sat · Jul 4", Episodes=12)]
NEW_YEAR = [row(Title="Crosses", Schedule="Wed · Jan 6", Episodes=1, First_episode=13,
                Carryover="yes"),
            row(Title="Starts Jan 2", Schedule="Sat · Jan 2", Episodes=12),
            row(Title="Starts Jan 8", Schedule="Fri · Jan 8", Episodes=12),
            row(Title="Starts Jan 9", Schedule="Sat · Jan 9", Episodes=12),
            row(Title="Later", Schedule="April 2027")]


def test_new_year_week_is_the_same_on_both_pages():
    a = linked(2026, OLD_YEAR, y2027=NEW_YEAR)
    b = linked(2027, NEW_YEAR, y2026=OLD_YEAR)
    week = (D(2026, 12, 28), D(2027, 1, 3))
    assert on_days(a, *week) == on_days(b, *week) == {
        (D(2026, 12, 30), "Crosses", 12), (D(2026, 12, 30), "Ends Dec 30", 12),
        (D(2027, 1, 2), "Starts Jan 2", 1)}


def test_neighbours_reach_jan_8_and_stay_out_of_the_directory():
    a = linked(2026, OLD_YEAR, y2027=NEW_YEAR)
    borrowed = {s["t"]: s["o"] for s in a["shows"] if s.get("o")}
    assert borrowed == {"Starts Jan 2": 2027, "Starts Jan 8": 2027}       # Jan 9 is past the reach
    listed = bc.static_shows(a, D(2026, 12, 23))
    assert listed.count("dir-row") == 3 and "Starts Jan 2" not in listed
    assert [t for _, t, _ in a["near"]["2027"]] == ["Starts Jan 2", "Starts Jan 8", "Starts Jan 9", "Later"]
    crosses = next(s for s in a["shows"] if s["t"] == "Crosses")
    assert crosses["yy"] == [2027]
    b = linked(2027, NEW_YEAR, y2026=OLD_YEAR)
    assert [s["t"] for s in b["shows"] if s.get("o")] == ["Ends Dec 30"]
    assert [t for _, t, _ in b["near"]["2026"]] == ["Ends Dec 30", "Ended in fall"]


def test_each_side_of_new_year_follows_its_own_workbook():
    # 2027 pushed the finale to Jan 13; 2026's row still says Jan 6.
    moved = [row(Title="Crosses", Schedule="Wed · Jan 13", Episodes=1, First_episode=13,
                 Carryover="yes")]
    a = linked(2026, OLD_YEAR[:1], y2027=moved)
    jan = {d for d, _, _ in on_days(a, D(2027, 1, 1), D(2027, 3, 31))}
    assert jan == {D(2027, 1, 13)} and a["shows"][0]["fin"] == "2027-01-13"
    w = bc.check_years(OLD_YEAR[:1], 2026, D(2026, 11, 1), [2026, 2027], {2027: moved})
    assert len(w) == 1 and "disagree after New Year" in w[0] and "2027-01-06" in w[0]
    lacking = lambda d: bc.check_years(OLD_YEAR[:1], 2026, d, [2026, 2027], {2027: NEW_YEAR[1:]})
    assert "Crosses — add them with --new-year 2027" in lacking(D(2026, 12, 1))[0]
    assert lacking(D(2026, 11, 30)) == []
    assert bc.check_years(OLD_YEAR, 2026, D(2026, 11, 1), [2026, 2027], {2027: NEW_YEAR}) == []


def test_a_year_started_early_still_shows_what_runs_into_it():
    # 2027's workbook holds one announcement and hasn't been topped up from 2026's yet.
    early = [row(Title="Announced", Schedule="April 2027")]
    old = OLD_YEAR + [row(Title="Weekly", Schedule="Fridays", Carryover="yes")]
    a, b = linked(2026, old, y2027=early), linked(2027, early, y2026=old)
    week = (D(2026, 12, 28), D(2027, 1, 10))
    assert on_days(a, *week) == on_days(b, *week)
    assert {(D(2027, 1, 6), "Crosses", 13), (D(2027, 1, 1), "Weekly", 0)} <= on_days(b, *week)
    assert [s["t"] for s in b["shows"] if not s.get("o")] == ["Announced"]


def test_a_sequel_announced_under_the_same_title_keeps_its_own_entry():
    # The run ends Dec 30; next year's workbook lists part 2 under the same title, undated.
    old, new = [row(Title="Same", Schedule="Wed · Oct 14", Episodes=12)], [row(Title="Same", Schedule="April 2027")]
    b = linked(2027, new, y2026=old)
    own, guest = b["shows"]
    assert own["i"] == "same" and not any(x[0] == 0 for x in b["airs"])       # still "date not announced"
    assert (guest["o"], guest["i"], guest["oi"]) == (2026, "same-2026", "same")


def test_december_without_next_years_workbook_warns():
    at = lambda d, years: bc.check_years([row()], 2027, d, years, {})
    assert "--new-year 2028" in at(D(2027, 12, 1), [2026, 2027])[0]
    assert at(D(2027, 11, 30), [2026, 2027]) == [] and at(D(2027, 12, 1), [2027, 2028]) == []


def test_year_switch_shows_at_most_three_years():
    pay = lambda y, years: {"year": y, "years": years}
    years = lambda y, ys: [int(v) for v in re.findall(r">(\d{4})</a>", bc.year_switch(pay(y, ys)))]
    assert bc.year_switch(pay(2026, [2026])) == ""
    assert years(2026, [2026, 2027]) == [2026, 2027]
    assert years(2026, [2026, 2027, 2028, 2029]) == [2026, 2027, 2028]
    assert years(2028, [2026, 2027, 2028, 2029]) == [2027, 2028, 2029]
    assert years(2029, [2026, 2027, 2028, 2029]) == [2027, 2028, 2029]
    html = bc.year_switch(pay(2027, [2026, 2027]))
    assert 'aria-current="page">2027<' in html and f'href="{bc.SITE}anime-calendar-2026.html"' in html


def test_new_year_command_starts_from_last_years_book_and_links_both_pages(tmp_path, monkeypatch):
    tpl = Path(bc.__file__).with_name("calendar-template.html")
    _year_book(tmp_path / "anime-calendar-data.xlsx", [row(Title="Only 2026", Schedule="Wed · Jul 1")])
    _year_book(tmp_path / "anime-calendar-data-2027.xlsx",
               [row(Title="Crosses", Schedule="Wed · Nov 24", Episodes=12)])
    monkeypatch.chdir(tmp_path)
    bc.main(["--new-year", "2028", "--today", "2027-12-01", "--template", str(tpl)])
    assert [r["Title"] for r in bc.read_rows(tmp_path / "anime-calendar-data-2028.xlsx")] == ["Crosses"]
    old, new = ((tmp_path / f"anime-calendar-{y}.html").read_text(encoding="utf-8") for y in (2027, 2028))
    assert 'data-year="2028"' in old and 'data-year="2027"' in new
    with pytest.raises(SystemExit):         # 2029 can't start from 2026's workbook
        bc.main(["--new-year", "2029", "--data", "anime-calendar-data.xlsx", "--template", str(tpl)])


def test_default_build_date_is_eastern():
    """A build at 7:47 PM EST on Jan 1 (00:47 UTC Jan 2) is dated Jan 1, not Jan 2."""
    late = dt.datetime(2027, 1, 2, 0, 47, tzinfo=UTC)
    assert bc.today_et(late) == D(2027, 1, 1)
    assert bc.today_et(dt.datetime(2027, 1, 2, 5, 1, tzinfo=UTC)) == D(2027, 1, 2)
