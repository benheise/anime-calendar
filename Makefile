# Common tasks. `make` builds; `make test` runs everything CI runs.
PY ?= python3
SWEEP_DATE ?= 2027-01-01
# The current year's workbook, checked in detail by verify.js; every other year gets smoke.js.
VERIFY_BOOK ?= anime-calendar-data-2027.xlsx
# One workbook per calendar year: anime-calendar-data.xlsx is 2026, later years are
# anime-calendar-data-<year>.xlsx, each building anime-calendar-<year>.html.
BOOKS := $(sort $(wildcard anime-calendar-data*.xlsx))

.PHONY: build check test unit verify install clean covers sources live

build:
	@for b in $(BOOKS); do $(PY) build_calendar.py --data $$b || exit 1; done

check:
	@for b in $(BOOKS); do $(PY) build_calendar.py --check --data $$b || exit 1; done

unit:
	$(PY) -m pytest -q

verify:
	$(PY) build_calendar.py --data $(VERIFY_BOOK) --today $(SWEEP_DATE) --out /tmp/anime-calendar-verify.html
	node verify.js /tmp/anime-calendar-verify.html $(SWEEP_DATE)
	@for b in $(filter-out $(VERIFY_BOOK),$(BOOKS)); do \
	  y=$${b#anime-calendar-data-}; y=$${y%.xlsx}; [ $$b = anime-calendar-data.xlsx ] && y=2026; \
	  $(PY) build_calendar.py --data $$b --today $(SWEEP_DATE) --out /tmp/anime-calendar-$$y-verify.html >/dev/null && \
	  node smoke.js /tmp/anime-calendar-$$y-verify.html $(SWEEP_DATE) || exit 1; done
	@rm -rf /tmp/anime-calendar-years && mkdir -p /tmp/anime-calendar-years
	@for b in $(BOOKS); do y=$${b#anime-calendar-data-}; y=$${y%.xlsx}; [ $$b = anime-calendar-data.xlsx ] && y=2026; \
	  $(PY) build_calendar.py --data $$b --today $(SWEEP_DATE) --out /tmp/anime-calendar-years/$$y.html >/dev/null || exit 1; done
	node years.js /tmp/anime-calendar-years/*.html

test: unit check verify

# What the listings and news feeds say that the calendar doesn't (needs network). Reports only.
sources:
	$(PY) sources.py

# Is the published site the committed one, and does it work? (needs network)
live:
	$(PY) live.py

# Match new rows on AniList and measure their covers (needs network). Review what it prints.
covers:
	@for b in $(BOOKS); do $(PY) build_calendar.py --fetch-covers --data $$b || exit 1; done

install:
	pip install -r requirements.txt
	npm ci

clean:
	rm -rf __pycache__ tests/__pycache__ .pytest_cache
