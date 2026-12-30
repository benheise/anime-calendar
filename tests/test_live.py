"""Tests for live.py, on made-up pages: no network, and Node is faked."""

import datetime as dt
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_calendar as bc  # noqa: E402
import live  # noqa: E402
import sources  # noqa: E402

NOW = dt.datetime(2027, 1, 4, 22, tzinfo=dt.timezone.utc)
ms = lambda days: int((NOW + dt.timedelta(days=days)).timestamp() * 1000)


def page(year, built="2027-01-01"):
    data = {"year": year, "shows": [{"t": "Soon", "im": "https://img/soon"}, {"t": "TBA time", "im": "https://img/tba"},
                                    {"t": "Later", "im": "https://img/later"}, {"t": "No cover"}],
            "airs": [[0, ms(2), 1, 1, 0], [1, "2027-01-10", 1, 1, 0], [2, ms(20), 1, 1, 0], [3, ms(1), 1, 1, 0]]}
    return f'<time datetime="{built}">x</time><script>\nconst PAYLOAD = {json.dumps(data)};\n</script>'


def setup(tmp_path, serve=None, down=(), built="2027-01-01", node=0):
    for y in (2026, 2027, 2028):
        (tmp_path / f"anime-calendar-{y}.html").write_text(page(y, built))
    asked = []

    def get(url, **_):
        name = url.split("?")[0].replace(bc.SITE, "")
        asked.append(name)
        if name in down:
            raise sources.SourceError("HTTP 404")
        if name.startswith("https://img/"):
            return b"img"
        return (serve or {}).get(name) or (tmp_path / (name or "anime-calendar-2027.html")).read_bytes()
    run = lambda *a, **k: SimpleNamespace(returncode=node, stdout="  FAIL: x\n9 passed, 1 failed", stderr="")
    return asked, live.check(NOW, tmp_path, get, run, lambda *_: None)


def test_a_healthy_site_has_no_problems_and_only_due_covers_are_fetched(tmp_path):
    asked, bad = setup(tmp_path)
    assert bad == []
    assert [a for a in asked if "img" in a] == ["https://img/soon", "https://img/tba"]


def test_each_kind_of_problem_is_reported(tmp_path):
    has = lambda text, **kw: any(text in b for b in setup(tmp_path, **kw)[1])
    assert has("not the committed page", serve={"anime-calendar-2028.html": b"old build"})
    assert has("does not serve 2027's page", serve={"": page(2026).encode()})       # New Year's switch missed
    assert has("is not up", down=["anime-calendar-2026.html"]) and has("main address is not up", down=[""])
    assert has("covers that don't load (run --fetch-covers --refresh): Soon", down=["https://img/soon"])
    assert has("sweeps may have stopped", built="2026-12-10")
    assert has("the years link up: FAIL: x", node=1)


def test_the_main_address_serves_this_year_or_the_latest_before_it():
    assert live.current_year([2026, 2027, 2028], dt.date(2027, 1, 1)) == 2027
    assert live.current_year([2026, 2027], dt.date(2028, 1, 1)) == 2027
