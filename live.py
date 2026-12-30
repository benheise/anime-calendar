#!/usr/bin/env python3
"""
live.py — is the published calendar the one in the repo, and does it work?
==========================================================================

  python3 live.py                 # after a deploy, and every week on GitHub (weekly.yml)

Everything else tests files before they are published. This reads the site itself:
  - every year's page is up and is byte for byte the committed one;
  - the main address serves the current year's page (US Eastern);
  - that page opens on this week with releases and no script errors (smoke.js), and the
    years link to each other (years.js);
  - it isn't stale: the sweeps run twice a month, so a build older than 20 days means they
    have stopped;
  - the covers of the shows releasing in the next two weeks still load.

Exit status 1 when anything is wrong. Needs `npm ci` for the two jsdom checks.
"""

import datetime
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import build_calendar as bc
import sources

STALE_DAYS = 20
SOON = datetime.timedelta(days=14)


def pages(folder="."):
    """{year: committed page} for every year that has one."""
    found = (re.fullmatch(r"anime-calendar-(\d{4})\.html", p.name) for p in Path(folder).iterdir())
    return {int(m[1]): Path(folder) / m[0] for m in sorted(filter(None, found), key=lambda m: m[1])}


def current_year(years, today):
    """The year the main address should serve: this one, or the latest earlier one."""
    return max((y for y in years if y <= today.year), default=min(years))


def covers_due(page, now):
    """{image URL: title} for the shows on a page releasing in the next two weeks."""
    data = json.loads(re.search(r"const PAYLOAD = (\{.*\});\n", page)[1])
    # A release is an instant in milliseconds, or a date when its time isn't announced.
    when = lambda x: (datetime.datetime.combine(datetime.date.fromisoformat(x), datetime.time(23, 59), bc.ET)
                      if isinstance(x, str) else datetime.datetime.fromtimestamp(x / 1000, bc.UTC))
    due = {a[0] for a in data["airs"] if now <= when(a[1]) <= now + SOON}
    return {data["shows"][i]["im"]: data["shows"][i]["t"] for i in sorted(due) if data["shows"][i].get("im")}


def check(now, folder=".", get=sources.fetch, run=subprocess.run, log=print):
    """Returns the list of problems."""
    today, bad, local = now.astimezone(bc.ET).date(), [], pages(folder)
    fresh = f"?v={int(now.timestamp())}"              # past the CDN's ten-minute cache
    live = {}

    def read(name):
        try:
            return get(bc.SITE + name + fresh)
        except sources.SourceError as e:
            bad.append(f"{name or 'the main address'} is not up: {e}")

    for year, path in local.items():
        live[year] = read(path.name)
        if live[year] is not None and live[year] != path.read_bytes():
            bad.append(f"{path.name} on the site is not the committed page: did the last deploy finish?")
    year = current_year(local, today)
    main = read("")
    if main is not None and main != live[year]:
        bad.append(f"the main address does not serve {year}'s page")
    log(f"  {len(local)} pages and the main address read; the main address should be {year}'s")

    if main is not None:
        text = main.decode("utf-8", "replace")
        built = datetime.date.fromisoformat(re.search(r'<time datetime="(\d{4}-\d\d-\d\d)"', text)[1])
        age = (today - built).days
        log(f"  built {built}, {age} day(s) ago")
        if age > STALE_DAYS:
            bad.append(f"the page is {age} days old: the twice-monthly sweeps may have stopped")
        images = covers_due(text, now)
        broken = []
        for url, title in images.items():
            try:
                get(url, gap=0.1)
            except sources.SourceError:
                broken.append(title)
        log(f"  {len(images) - len(broken)} of {len(images)} covers due in the next two weeks load")
        if broken:
            bad.append(f"covers that don't load (run --fetch-covers --refresh): {', '.join(broken)}")

    if all(v is not None for v in [main, *live.values()]):
        with tempfile.TemporaryDirectory() as tmp:
            for y, body in live.items():
                (Path(tmp) / f"anime-calendar-{y}.html").write_bytes(body)
            jobs = [("the main page works", ["node", "smoke.js", f"{tmp}/anime-calendar-{year}.html", str(today)])]
            if len(live) > 1:
                jobs.append(("the years link up", ["node", "years.js", *sorted(map(str, Path(tmp).glob("*.html")))]))
            for what, cmd in jobs:
                r = run(cmd, cwd=folder, capture_output=True, text=True)
                tail = (r.stdout + r.stderr).strip().splitlines() or ["no output"]
                log(f"  {what}: {tail[-1]}")
                if r.returncode:
                    bad.append(f"{what}: " + "; ".join(x.strip() for x in tail if "FAIL" in x or "Error" in x)[:600])
    return bad


def main():
    now = datetime.datetime.now(bc.UTC)
    print(f"live.py — {bc.SITE} — {now.astimezone(bc.ET):%a %b %d, %Y, %I:%M %p} ET")
    bad = check(now)
    for b in bad:
        print(f"  PROBLEM: {b}")
    print("\n" + (f"{len(bad)} problem(s) on the live site" if bad else "The live site is right."))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
