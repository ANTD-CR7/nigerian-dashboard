"""
FILE: project/database/seed/export_seed.py

PURPOSE:
    Regenerates data_sources.csv, indicators.csv, and observations.csv in
    this folder from the LIVE database (audit #85 -- the committed seed
    drifts out of sync with the live DB as collectors run daily, and had
    fallen to 126/12,197 rows against a live 493/356,251 by 2026-12-08).

    Uses the public, read-only anon key -- intentionally public, enforced
    read-only by RLS (see CLAUDE.md Hard Rule #1 and CONTRIBUTING.md).
    This script only ever issues GET requests; it cannot write to the
    live database.

    Audit #10/#107: this key used to be its own hardcoded literal here
    (a 20th copy of the same string main.py, shared.js and every page
    also hardcoded) -- now read from the SUPABASE_KEY env var, the same
    one main.py already requires, so there's exactly one place a rotated
    key needs updating per runtime (the live env var here, npe-config.js
    for the browser).

HOW TO RUN:
    SUPABASE_KEY=<the anon key, e.g. from Render's env vars or
    project/frontend/npe-config.js> python project/database/seed/export_seed.py

    Safe to run anytime. Review the resulting git diff before committing
    a reseed -- a huge unexplained swing in row counts is worth a second
    look before trusting it as the new snapshot.

NOTE on keeping this from drifting again: this script isn't wired into
any schedule. Periodically re-running it (e.g. every few months, or
before a demo/presentation) is a manual step for now; turning it into a
scheduled job is a separate decision (it would mean a new process
touching the live DB on a timer) left for later.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SEED_DIR = Path(__file__).parent
SUPABASE_URL = "https://fjsytcmcxapfbrwvawmu.supabase.co/rest/v1"
ANON_KEY = os.environ.get("SUPABASE_KEY")
if not ANON_KEY:
    sys.exit(
        "SUPABASE_KEY is not set. This script needs the public anon key -- "
        "the same value main.py reads from this env var, or the current "
        "NPE_SB_KEY in project/frontend/npe-config.js. Example:\n"
        "  SUPABASE_KEY=<key> python project/database/seed/export_seed.py"
    )
HEADERS = {"apikey": ANON_KEY, "Authorization": f"Bearer {ANON_KEY}"}
PAGE_SIZE = 1000


def _get_page(path: str, offset: int, attempts: int = 5) -> list[dict]:
    """One page, with retries. A plain OFFSET-paginated full-table scan over
    356k+ rows gets slower every page (Postgres has to scan-and-discard the
    first `offset` rows each time) and was confirmed live to eventually 500
    once the offset got large enough -- so this is also used per-indicator
    (see _get_observations), where the max offset needed is ~6,100 rows,
    not 356,000."""
    req = urllib.request.Request(
        f"{SUPABASE_URL}/{path}",
        headers={**HEADERS, "Range-Unit": "items", "Range": f"{offset}-{offset + PAGE_SIZE - 1}"},
    )
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, ConnectionError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(2 * (attempt + 1))
    return []


def _get_all(table: str, order: str) -> list[dict]:
    """Paginate past PostgREST's default 1,000-row response cap."""
    rows: list[dict] = []
    offset = 0
    while True:
        batch = _get_page(f"{table}?select=*&order={order}", offset)
        rows.extend(batch)
        if len(batch) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return rows


def _get_observations(indicator_ids: list[str]) -> list[dict]:
    """One bounded fetch per indicator (max ~6,100 rows/indicator, confirmed
    live) instead of one long OFFSET-paginated scan over all 356k+ rows."""
    rows: list[dict] = []
    for n, iid in enumerate(indicator_ids, 1):
        offset = 0
        while True:
            batch = _get_page(
                f"observations?select=indicator_id,obs_date,value,source&indicator_id=eq.{iid}&order=obs_date",
                offset,
            )
            rows.extend(batch)
            if len(batch) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
        if n % 50 == 0 or n == len(indicator_ids):
            print(f"  observations: {n}/{len(indicator_ids)} indicators, {len(rows)} rows so far")
    return rows


def _write_csv(name: str, rows: list[dict], fieldnames: list[str]) -> None:
    with open(SEED_DIR / name, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("" if row.get(k) is None else row[k]) for k in fieldnames})


def main() -> None:
    data_sources = _get_all("data_sources", "code")
    _write_csv("data_sources.csv", data_sources, ["code", "full_name", "website"])
    print(f"data_sources: {len(data_sources)} rows")

    indicators = _get_all("indicators", "id")
    _write_csv("indicators.csv", indicators, ["id", "name", "unit", "description", "source", "concept"])
    print(f"indicators: {len(indicators)} rows")

    observations = _get_observations([row["id"] for row in indicators])
    _write_csv("observations.csv", observations, ["indicator_id", "obs_date", "value", "source"])
    print(f"observations: {len(observations)} rows")

    print("Export complete -- review the git diff before committing.")


if __name__ == "__main__":
    main()
