# NPEDATA - NBS real GDP growth rate connector (audit #83).
#
# Copyright 2026 Taoheed Abdulmanan Olaosebikan. Apache-2.0.
# Provenance fingerprint 3b191f211c44c1286fd5ec5cf9ddb867988c33da3ea228040c9a7b53226c6966
#
# Nothing has collected the platform's existing "gdp_growth" id going
# forward -- confirmed live, it's stale since 2024-10-01 (Q4 2024) even
# though NBS has published 8 more quarters since. NBS's GDP microdata
# catalog (NGA-NBS-GDP, catalog id 147 -- same NADA API shape as
# nbs_cpi_state.py) has a quarterly report for every quarter from Q1 2025
# on, each either a standalone .xlsx ("... GDP Tables") or a .zip bundling
# a .pdf and a .xlsx (both confirmed live, e.g. resource 1259 and
# resource 1442's Q3_2026_GDP.xlsx member).
#
# Every one of those .xlsx files (confirmed across Q1 2025, Q2 2025 and
# Q3 2026 samples -- different quarters, same shape) has a sheet literally
# named "real gdp growth rate %" with a headline row labelled
# " GDP at 2019 constant price" (leading space and all) giving the
# economy-wide YoY real growth rate for each quarter -- not a value this
# connector computes itself, NBS's own stated figure. Column headers are a
# two-row pair: a sparse year row (2024/2025/...) forward-filling across
# the columns under it, and a quarter-label row (Q1..Q4, then "Total" --
# skipped, it's the annual average, not a quarter). This generalises past
# the exact "2019 constant price" wording too, in case of a future
# rebasing: the headline row is found by requiring both "GDP" and
# "CONSTANT PRICE" in the label, not an exact string match.
#
# Pre-2025 files (GDP_Expenditure_Income_Approach_Q1-Q2_2024.xlsx,
# Q4_GDP_2024.xlsx) were NOT inspected and are deliberately left alone:
# NBS rebased GDP in 2025 (base year 2010 -> 2019), and the existing stale
# gdp_growth rows already on-platform predate that rebasing (confirmed:
# this feed's own Q4 2024 figure, 3.756%, differs from the stale row
# already stored for that quarter, 3.97% -- a real rebasing-driven
# revision, not a bug). Silently overwriting pre-rebasing history with
# rebased figures is a value correction, not a forward-fill, and needs
# its own reviewed correction file per CLAUDE.md hard rule #2, not this
# collector. fetch() therefore only ever yields quarters >= 2025 Q1.
#
# Date convention: quarter-END (2025-03-31, not 2025-01-01) -- audit #84,
# matching every other gdp_* series. gdp_growth's pre-2025 rows used
# quarter-START; project/database/corrections/2026-12-10_gdp_date_convention.sql
# rewrites those to match.
#
# Multiple files republish the same already-seen quarter (e.g. Q1 2025's
# figure appears again, to the same value, in every later quarter's
# file) -- harmless, but to avoid noisy spurious "conflicting value"
# warnings from float-noise-level differences between republications
# (observed: 3.132033251858779 vs ...858786 for the same quarter across
# two files), resources are processed newest-first and a quarter already
# satisfied by a newer file is never re-parsed from an older one.

from __future__ import annotations

import io
import json
import re
import urllib.request
import zipfile

import openpyxl

from .base import Connector

RESOURCES_URL = "https://microdata.nigerianstat.gov.ng/index.php/api/catalog/resources/NGA-NBS-GDP"
SHEET_NAME = "real gdp growth rate %"
_QUARTER_END = {"Q1": "03-31", "Q2": "06-30", "Q3": "09-30", "Q4": "12-31"}


def _get(url: str, timeout: float = 60.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "npedata-collector/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _iter_gdp_report_resources():
    """Yields (resource_id, filename, raw .xlsx bytes) for every GDP report
    resource that has an .xlsx member, newest first (the catalog API already
    returns resources in that order)."""
    payload = json.loads(_get(RESOURCES_URL).decode("utf-8"))
    for res in payload.get("resources") or []:
        # No title filter: this catalog (NGA-NBS-GDP) is already GDP-only,
        # and titles are inconsistent about the string "GDP" -- most say
        # "Gross Domestic Product" in full (confirmed live), so filtering
        # on it would silently drop almost every real report.
        filename = (res.get("filename") or res.get("file_name") or "")
        url = res.get("url") or _download_url(res)
        if not url:
            continue
        try:
            if filename.lower().endswith(".xlsx"):
                raw = _get(url)
                yield res.get("resource_id"), filename, raw
            elif filename.lower().endswith(".zip"):
                blob = _get(url)
                with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                    members = [n for n in zf.namelist() if n.lower().endswith(".xlsx")]
                    if not members:
                        continue
                    yield res.get("resource_id"), members[0], zf.read(members[0])
        except Exception:
            continue  # one bad/unreachable resource must not abort the whole run


def _download_url(res: dict) -> str | None:
    rid = res.get("resource_id")
    if not rid:
        return None
    return f"https://microdata.nigerianstat.gov.ng/index.php/catalog/147/download/{rid}"


def _parse_real_growth_rows(xlsx_bytes: bytes):
    """Yields (year, quarter_label, value) for the headline real-GDP-growth
    row of an NBS GDP Tables workbook, or nothing if this file doesn't have
    the expected sheet/row (older pre-rebasing formats, parse failures)."""
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    sheet_names = {name.strip().lower(): name for name in wb.sheetnames}
    real_name = sheet_names.get(SHEET_NAME)
    if real_name is None:
        return
    ws = wb[real_name]
    rows = list(ws.iter_rows(values_only=True))

    quarter_row_idx = None
    for i, row in enumerate(rows[:15]):
        labels = [str(c).strip() for c in row if c is not None]
        if sum(1 for lab in labels if re.fullmatch(r"Q[1-4]", lab)) >= 2:
            quarter_row_idx = i
            break
    if quarter_row_idx is None or quarter_row_idx == 0:
        return
    quarter_row = rows[quarter_row_idx]
    year_row = rows[quarter_row_idx - 1]

    col_year = {}
    current_year = None
    for col, cell in enumerate(year_row):
        if isinstance(cell, (int, float)) and 2000 <= cell <= 2100:
            current_year = int(cell)
        if current_year is not None:
            col_year[col] = current_year

    headline = None
    for row in rows:
        label = str(row[0] or "").strip().upper()
        if "GDP" in label and "CONSTANT PRICE" in label:
            headline = row
            break
    if headline is None:
        return

    for col, label in enumerate(quarter_row):
        if col == 0 or label is None:
            continue
        label = str(label).strip()
        if label not in _QUARTER_END:
            continue
        year = col_year.get(col)
        if year is None or col >= len(headline):
            continue
        value = headline[col]
        if not isinstance(value, (int, float)):
            continue
        yield year, label, value


class NBSGDPGrowthConnector(Connector):
    name = "nbs_gdp_growth"
    source_label = "NBS"

    def fetch(self, min_year: int = 2025):
        # Each report republishes ~2 trailing years of quarters (confirmed:
        # the single newest file alone already covered every quarter back
        # to min_year), so once a file's own earliest column reaches back
        # to min_year, every older resource in the catalog can only repeat
        # quarters we already have from a newer (more authoritative)
        # republication. Stopping here (rather than crawling all 14
        # resources every run) is the difference between ~30s and ~30min
        # of download time against this slow server, for a connector that
        # only needs to notice ONE new quarter every ~3 months.
        satisfied = set()
        for _resource_id, _filename, raw in _iter_gdp_report_resources():
            try:
                parsed = list(_parse_real_growth_rows(raw))
            except Exception:
                continue
            min_year_seen = None
            for year, label, value in parsed:
                min_year_seen = year if min_year_seen is None else min(min_year_seen, year)
                if year < min_year or (year, label) in satisfied:
                    continue
                satisfied.add((year, label))
                yield {
                    "indicator_id": "gdp_growth",
                    "obs_date": f"{year}-{_QUARTER_END[label]}",
                    "value": value,
                    "source": self.source_label,
                }
            if min_year_seen is not None and min_year_seen <= min_year:
                break
