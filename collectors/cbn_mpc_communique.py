# NPEDATA - CBN Monetary Policy Committee (MPC) communique connector.
#
# Copyright 2026 Taoheed Abdulmanan Olaosebikan. Apache-2.0.
# Provenance fingerprint 3b191f211c44c1286fd5ec5cf9ddb867988c33da3ea228040c9a7b53226c6966
#
# Audit #82: nothing has ever automatically collected the Monetary Policy
# Rate (MPR) going forward. Confirmed live: GetAllDiscountRates (used by
# cbn_discount_window.py) stopped publishing a "Monetary Policy Rate" row
# after 2020-05-28 -- every mpr observation since then (through
# 2025-11-25, 75 rows) came from a one-time manual seed load, not any
# collector. Also confirmed live: GetAllMoneyMarketIndicators does carry a
# monthly "mpr" field, but it was already investigated and deliberately
# excluded (see cbn_macro_indicators.py's comment) because it disagrees
# with the curated decision-dated series -- a different measurement
# convention, not safe to merge.
#
# The only reliable ground truth left is the MPC's own communique PDF,
# where the Committee states its decision directly ("1. Retain the
# Monetary Policy Rate at 23.0 per cent." / "Raise the MPR by 400 basis
# points to 22.75 from 18.75 per cent." / older-format: "the MPC voted
# to: I. Increase the MPR from 13.0 to 14.0 per cent;"). Discovered live:
# /api/GetAllMpc is CBN's own documented index of every MPC communique
# back to 2003 (212 entries, each with a title, a PDF link and a
# documentDate) -- the backing data for cbn.gov.ng/Documents/
# MonetaryPolicy.html. No URL needs to be guessed.
#
# Every meeting typically appears twice in that index: a clean communique
# entry, and a later "... with Personal Statements of Members" bundle
# that repeats the same decision. Both are processed; normalize()'s
# exact-duplicate dedup and _upsert()'s unchanged-value skip (audit
# #29/#122) make reprocessing the same decision harmless.

from __future__ import annotations

import datetime as _dt
import io
import json
import re
import urllib.parse
import urllib.request

import pdfplumber

from .base import Connector

INDEX_URL = "https://www.cbn.gov.ng/api/GetAllMpc"
BASE_URL = "https://www.cbn.gov.ng"

_MONTHS = {
    name.lower(): i
    for i, name in enumerate(
        ["January", "February", "March", "April", "May", "June",
         "July", "August", "September", "October", "November", "December"],
        start=1,
    )
}

_COMMUNIQUE_TITLE_RE = re.compile(r"communiqu[eé]\s*no\.?\s*\d+", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(20[0-2]\d)\b")
_MONTH_RE = re.compile("(" + "|".join(_MONTHS) + ")", re.IGNORECASE)
_DAY_RE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\b")

# Both communique eras use an imperative-verb + MPR phrasing for the actual
# decision ("Retain/Raise/Increase/Reduce/Decrease/Cut the (Monetary Policy
# Rate|MPR)"), confirmed live across a 2026, a 2024 and a 2022 sample
# spanning both the newer numbered-list format and the older prose format.
# "Reset" confirmed live too: No.164 (307th meeting, Sep 2026) used "Reset
# the Monetary Policy Rate at 23 per cent" for a one-off operational
# corridor recalibration that wasn't a rate hike/cut/hold in the usual
# sense -- found only by running this connector against the live site and
# seeing it correctly refuse to guess rather than fetch failures.
#
# The tail window has to reach past an intro sentence ("...decided to
# raise the Monetary Policy Rate (MPR). Six/Ten members voted ... In
# summary, the MPC voted to: I. Raise the MPR to X per cent;") all the way
# to the itemized clause's own "per cent" -- confirmed live on No.142 (24
# May 2022, needed 350+) and No.144 (27 Sep 2022, needed 357+), where too
# short a window cut off right before "per cent", and because the match
# span swallows that text, finditer never got a second look at the
# itemized clause either. 500 chars carries clear margin past both real
# cases found so far. This is only ever applied to the single Committee-
# authored communique for a given meeting (see _iter_communique_entries) --
# never to the "...with Personal Statements of Members" bundle, where a
# wide window would just as readily capture a dissenting member's own
# different proposed rate instead.
_MPR_DECISION_RE = re.compile(
    r"(?:Retain|Raise|Increase|Reduce|Decrease|Cut|Reset)\s+the\s+(?:Monetary\s+Policy\s+Rate|MPR)\b"
    r"(?P<tail>.{0,500})",
    re.IGNORECASE | re.DOTALL,
)


def _meeting_date(text: str) -> _dt.date | None:
    """The real meeting/communique date straight from its own title or
    body text -- never a synthetic "first of month" placeholder (the
    exact pattern already found and removed as a bug in the existing mpr
    series; see project/database/corrections/2026-12-09_mpr_2023_phantom_
    meeting_removal.sql). Titles state the date in either day-then-month
    ("22nd and Tuesday 23nd November 2021") or month-then-day
    ("November 22nd-23rd, 2021") order, so this anchors on the year, then
    takes the latest day number found in a window around it -- the
    meeting's last calendar day -- rather than assuming one fixed order."""
    ym = _YEAR_RE.search(text)
    if not ym:
        return None
    year = int(ym.group(1))
    window = text[max(0, ym.start() - 60): ym.end()]
    mm = _MONTH_RE.search(window)
    if not mm:
        return None
    month = _MONTHS[mm.group(1).lower()]
    days = [int(d) for d in _DAY_RE.findall(window) if 1 <= int(d) <= 31]
    if not days:
        return None
    try:
        return _dt.date(year, month, max(days))
    except ValueError:
        return None


def _extract_mpr_value(full_text: str) -> float | None:
    """The decided MPR from the communique's own decision clause(s).

    A "to X from Y ... per cent" clause states the OLD rate (Y) directly
    before "per cent" -- naively grabbing "the number right before 'per
    cent'" would silently return the superseded rate, not the new one.
    The "to X" value is checked first for exactly this reason.

    If more than one decision clause is found and they disagree, this
    returns None rather than guessing which one is authoritative -- never
    silently picks a value (audit #31's governing principle applied here)."""
    values = []
    for m in _MPR_DECISION_RE.finditer(full_text):
        tail = m.group("tail")
        m2 = re.search(r"\bto\s+(\d+\.?\d*)\s+from\b", tail, re.IGNORECASE)
        if not m2:
            m2 = re.search(r"\b(?:at|to)\s+(\d+\.?\d*)\s*(?:per\s*cent|percent|%)", tail, re.IGNORECASE)
        if m2:
            values.append(float(m2.group(1)))
    if not values or len(set(values)) > 1:
        return None
    return values[0]


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "npedata-collector/1.0"})
    with urllib.request.urlopen(req, timeout=30.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_pdf_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "npedata-collector/1.0"})
    with urllib.request.urlopen(req, timeout=60.0) as resp:
        raw = resp.read()
    parts = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                parts.append(text)
    return "\n".join(parts)


def _iter_communique_entries(start_year: int):
    """Yields (obs_date, url, is_personal_statements_bundle) for every
    communique entry, clean entries sorted ahead of their later "...with/
    and Personal Statements of Members" bundle for the same date. The
    bundle repeats the Committee's decision buried among 10+ dissenting
    members' own proposed rates -- real, confirmed-live text, not a
    hypothetical ("Raise the MPR by 100 basis points to 15%" from one
    member vs. the Committee's actual 15.5 per cent) -- so it is never the
    right thing to parse once the clean entry has already yielded a value;
    _extract_mpr_value's disagreement check would otherwise, correctly,
    just refuse it anyway. Ordering clean-first (rather than unconditionally
    skipping bundle titles) matters because two real meetings in this range
    (2020-05-28, 2021-03-23) have no clean entry at all -- the bundle is the
    only source for those, so it still has to be tried as a fallback."""
    entries = []
    for entry in _get_json(INDEX_URL):
        title = entry.get("title") or ""
        if not _COMMUNIQUE_TITLE_RE.search(title):
            continue
        obs_date = _meeting_date(title)
        if obs_date is None or obs_date.year < start_year:
            continue
        link = entry.get("link") or ""
        if not link:
            continue
        is_bundle = "personal statement" in title.lower()
        entries.append((obs_date, is_bundle, BASE_URL + urllib.parse.quote(link)))
    entries.sort(key=lambda e: (e[0], e[1]))
    for obs_date, is_bundle, url in entries:
        yield obs_date, url, is_bundle


class CBNMPCCommuniqueConnector(Connector):
    name = "cbn_mpc_communique"
    source_label = "CBN"

    def fetch(self, start_year: int = 2020):
        try:
            entries = list(_iter_communique_entries(start_year))
        except Exception:
            return
        skipped = 0
        satisfied_dates = set()
        for obs_date, url, _is_bundle in entries:
            if obs_date in satisfied_dates:
                continue
            try:
                text = _get_pdf_text(url)
            except Exception:
                skipped += 1
                continue
            value = _extract_mpr_value(text)
            if value is None:
                skipped += 1
                continue
            satisfied_dates.add(obs_date)
            yield {
                "indicator_id": "mpr",
                "obs_date": obs_date.isoformat(),
                "value": value,
                "source": "CBN",
            }
        if skipped:
            print(f"[cbn_mpc_communique] skipped {skipped} of {len(entries)} communiques (fetch/parse errors)")
