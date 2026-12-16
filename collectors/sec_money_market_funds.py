# NPEDATA - SEC money market mutual fund monthly return (ROE) connector.
#
# Copyright 2026 Taoheed Abdulmanan Olaosebikan. Apache-2.0.
# Provenance fingerprint 3b191f211c44c1286fd5ec5cf9ddb867988c33da3ea228040c9a7b53226c6966
#
# sec.gov.ng publishes a "Monthly Update on Registered Mutual Funds" xlsx for
# every month, linked from one index page per year:
#   https://sec.gov.ng/for-operators/keep-track-of-capital-market-data/
#   net-asset-value-data/monthly-net-asset-value-for-collective-investment-
#   schemes/{year}-monthly-nav-for-cis/
# No WAF encountered (confirmed live 2026-12-16, plain unauthenticated GET),
# unlike pencom.gov.ng (406 on every plain request from this environment --
# left uncollected for now rather than spoofing a browser to get past it).
#
# Filename convention and column layout both drift year to year -- confirmed
# live by diffing a 2022 file against a 2026 file: 2022's header is S/N,
# FUND MANAGER, FUND, <asset-class breakdown columns>, ..., "Return on Equity
# (RoE)"; 2026's is S/N, FUND, FUND MANAGER, <financial columns>, ...,
# "RETURN ON EQUITY (ROE)" -- different column order, different casing,
# different asset-class columns present at all. Column *position* is NOT
# safe to hardcode; only the header *text* ("FUND", something containing
# "ROE") is stable, found by name each time, same approach as
# fmdq_nibor.py's tenor/date columns.
#
# Every monthly sheet is itself divided into fund-category sections by a
# header row (col A text, col B blank) -- "EQUITY BASED FUNDS", "MONEY
# MARKET FUNDS", "BOND/FIXED INCOME FUNDS", etc, each closed by a "Sub
# Total" row of the same shape. This connector only extracts the "MONEY
# MARKET FUNDS" section (the tweet-sourced north star's "money market fund
# yields" category -- see [[project_data_scope_north_star]] in memory);
# other fund categories are a separate, not-yet-built connector.
#
# The ROE column is a fraction (0.0138 = 1.38%), not an already-scaled
# percent number -- confirmed against the project's own convention for
# Percent (%) indicators (mpr/inflation store e.g. 23.0000 for 23%), so
# this connector multiplies by 100 before yielding. This is a *monthly*
# return, not an annualised yield -- named and labelled as such, not
# rounded up to "yield" just because that's the word in the source tweet.
#
# A fund's own ROE cell is occasionally a literal "#DIV/0!" string (a
# fund with zero prior-month NAV, confirmed in the Sept 2026 file on a
# newly-registered fund) -- skipped, never coerced to 0 or guessed.
#
# obs_date is the last calendar day of the report's own month (parsed from
# the sheet's title row, e.g. "...AS AT 30TH SEPTEMBER, 2026" / "...AS AT
# 31ST JANUARY, 2022") via calendar.monthrange, not the literal day digit
# in the title text -- same date-derivation approach as budget_office.py.
#
# Spot-verified live samples: 2022-01 and 2026-09 both parse cleanly (52
# distinct money-market funds found across every 2026 file). Index pages
# for 2019-2021 exist (linked from the year picker) but were not
# individually parse-verified before this connector shipped -- if their
# column/section structure differs the way Budget Office's pre-2018
# reports did, _parse_money_market_section returns nothing for that file
# rather than guessing, and the connector's own skip counter (never a bare
# except/continue, audit #90 pattern) makes that visible in the run log
# instead of silently losing data.

from __future__ import annotations

import calendar
import datetime
import io
import re
import threading
import time
import urllib.request

import openpyxl

from .base import Connector

BASE = "https://sec.gov.ng"
YEAR_INDEX = (
    BASE + "/for-operators/keep-track-of-capital-market-data/net-asset-value-data/"
    "monthly-net-asset-value-for-collective-investment-schemes/{year}-monthly-nav-for-cis/"
)

_XLSX_HREF_RE = re.compile(r'href="(/documents/[^"]+\.xlsx)"', re.IGNORECASE)
_MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)
_TITLE_DATE_RE = re.compile(
    r"as\s+at\s+\d+(?:st|nd|rd|th)?\s+(" + "|".join(_MONTHS) + r")[,.]?\s*(\d{4})",
    re.IGNORECASE,
)
_SECTION_RE = re.compile(r"[^a-z0-9]+")


def _slugify(text: str) -> str:
    return _SECTION_RE.sub("_", text.strip().lower()).strip("_")


def _get_once(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "npedata-collector/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        declared = resp.headers.get("Content-Length")
    if declared is not None and len(raw) != int(declared):
        raise ValueError(f"truncated download: got {len(raw)} bytes, server declared {declared}")
    return raw


def _get(url: str, timeout: float = 60.0, attempts: int = 3, backoff: float = 10.0) -> bytes:
    """Hard per-attempt timeout via an abandoned daemon thread, plus a
    backoff retry and a byte-count-vs-Content-Length check -- this server
    silently truncates on roughly 1 in 3 requests (confirmed live 2026-12-16:
    a plain `curl` first attempt returned HTTP 200 with 113,944 of a
    declared 134,589 bytes, no error, succeeding only on a bare retry)."""
    last_exc: Exception | None = None
    for attempt in range(attempts):
        result: list = []
        error: list = []

        def worker(result=result, error=error):
            try:
                result.append(_get_once(url, timeout))
            except Exception as exc:
                error.append(exc)

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        t.join(timeout * 1.5)
        if t.is_alive():
            last_exc = TimeoutError(f"fetch of {url} exceeded {timeout * 1.5:.0f}s, abandoning")
        elif error:
            last_exc = error[0]
        else:
            return result[0]
        if attempt < attempts - 1:
            time.sleep(backoff * (2 ** attempt))
    raise last_exc


def _iter_resources(start_year: int = 2019, end_year: int | None = None):
    """Yields every monthly xlsx URL from start_year through end_year
    (default: the current year), discovered from each year's fixed-URL
    index page. A year with no reports yet (or a 404, e.g. a future year)
    yields nothing rather than raising."""
    end_year = end_year or datetime.date.today().year
    for year in range(start_year, end_year + 1):
        try:
            html = _get(YEAR_INDEX.format(year=year)).decode("utf-8", errors="replace")
        except Exception:
            continue
        for path in sorted(set(_XLSX_HREF_RE.findall(html))):
            yield BASE + path


def _find_title_date(ws) -> tuple[int, int] | tuple[None, None]:
    """Scans the first few rows for the "...AS AT <day> <Month>, <Year>"
    title text and returns (year, month)."""
    for row in ws.iter_rows(min_row=1, max_row=5):
        for cell in row:
            if not isinstance(cell.value, str):
                continue
            m = _TITLE_DATE_RE.search(cell.value)
            if m:
                month_name, year = m.group(1).lower(), int(m.group(2))
                month = _MONTHS.index(month_name) + 1
                return year, month
    return None, None


def _find_header_row(ws):
    """Returns (row_index, {normalized_header_text: col_index}) for the
    row whose first cell is "S/N" -- found by content, not a fixed row
    number, since the title row's height/wrapping differs across years."""
    for row in ws.iter_rows(min_row=1, max_row=10):
        first = row[0].value
        if isinstance(first, str) and first.strip().upper() == "S/N":
            header = {}
            for cell in row:
                if isinstance(cell.value, str) and cell.value.strip():
                    header[cell.value.strip().upper()] = cell.column - 1
            return row[0].row, header
    return None, {}


def _find_column(header: dict, *, equals: str = None, contains: str = None):
    if equals is not None:
        return header.get(equals.upper())
    if contains is not None:
        for text, idx in header.items():
            if contains.upper() in text:
                return idx
    return None


def _parse_money_market_section(raw: bytes):
    """Yields (fund_name, roe_fraction) for every row under the "MONEY
    MARKET FUNDS" section header, up to (not including) the next section-
    like row (another category, or that section's own "Sub Total")."""
    wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    ws = wb.worksheets[0]

    year, month = _find_title_date(ws)
    if year is None:
        return

    header_row_idx, header = _find_header_row(ws)
    if header_row_idx is None:
        return
    fund_col = _find_column(header, equals="FUND")
    roe_col = _find_column(header, contains="ROE")
    if fund_col is None or roe_col is None:
        return

    in_money_market = False
    for row in ws.iter_rows(min_row=header_row_idx + 1, max_row=ws.max_row):
        values = [c.value for c in row]
        if not values:
            continue
        first, second = values[0], values[1] if len(values) > 1 else None
        # A section/sub-total row: first cell is text, second cell is blank.
        if isinstance(first, str) and (second is None or (isinstance(second, str) and not second.strip())):
            in_money_market = first.strip().upper() == "MONEY MARKET FUNDS"
            continue
        if not in_money_market:
            continue
        fund_name = values[fund_col] if fund_col < len(values) else None
        roe = values[roe_col] if roe_col < len(values) else None
        if not isinstance(fund_name, str) or not fund_name.strip():
            continue
        if not isinstance(roe, (int, float)):
            continue  # e.g. a literal "#DIV/0!" string -- never guessed
        yield fund_name.strip(), float(roe), year, month


class SECMoneyMarketFundConnector(Connector):
    name = "sec_mmf"
    source_label = "SEC"

    def fetch(self, start_year: int = 2019):
        # Audit #90 pattern (see budget_office.py/fmdq_nibor.py): a bare
        # "except: continue" per resource with no count would make a
        # systematic break (the site retitling/restructuring the sheet)
        # look identical to "legitimately nothing new" -- loud instead.
        seen = skipped = 0
        for url in _iter_resources(start_year=start_year):
            seen += 1
            try:
                raw = _get(url)
                rows = list(_parse_money_market_section(raw))
            except Exception:
                skipped += 1
                continue
            if not rows:
                skipped += 1
                continue
            for fund_name, roe, year, month in rows:
                last_day = calendar.monthrange(year, month)[1]
                obs_date = datetime.date(year, month, last_day).isoformat()
                yield {
                    "indicator_id": f"secmmf_{_slugify(fund_name)}",
                    "obs_date": obs_date,
                    "value": roe * 100,
                    "source": "SEC",
                }
        if skipped:
            print(f"[{self.name}] skipped {skipped} of {seen} resources (fetch/parse errors)")
