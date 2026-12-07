# NPEDATA - Budget Office of the Federation connector (Revenue + Fiscal
# Deficit pilot).
#
# Copyright 2026 Taoheed Abdulmanan Olaosebikan. Apache-2.0.
# Provenance fingerprint 3b191f211c44c1286fd5ec5cf9ddb867988c33da3ea228040c9a7b53226c6966
#
# budgetoffice.gov.ng is a Joomla site. Its "Quarterly Budget Implementation
# Report" category lists a per-year sub-category back to 2009, each with
# ~4 quarterly report PDFs (.../download action URLs, same Joomla-document
# shape as DMO -- no WAF encountered here, unlike DMO).
#
# Every report has a "Table 3.9: FGN Budget Expenditure and Fiscal Account"
# page -- confirmed present and identically titled in samples spanning 2018,
# 2021 and 2026, though its page number shifts between reports, so it's
# found by searching page text for the title, never a fixed page index.
#
# Column structure is positionally stable even though header wording isn't:
# every sample's table rows are [S/No, Item, PriorYearAnnualBudget,
# CurrentYearAnnualBudget, CurrentYearQuarterlyBudget, PriorYearQuarterActual,
# CurrentYearQuarterActual, Variance, Variance%]. Column index 6 is always
# the current-quarter actual value in both the 2018 and 2026 samples despite
# their header text differing.
#
# Row LABELS drift more than DMO's did -- real risk, confirmed, not
# hypothetical: Revenue is "TOTAL RETAINED REVENUE" in 2018 vs "AGGREGATE
# FEDERAL GOVERNMENT REVENUE" in 2026; "Capital Expenditure" has the year
# baked into its label ("Sub-Total (Capital 2018)"); and 2018 has two
# plausible "Total Expenditure" lines with no equivalent in 2026. Only two
# metrics are robustly identifiable across years (confirmed with the user
# before building anything else):
#   - Revenue: always the first lettered row, S/No == "A".
#   - Fiscal Deficit: always has "deficit" in its label.
# Recurrent/Capital/Total Expenditure are explicitly out of scope.
#
# The server itself is unusually slow and occasionally silently truncates:
# throughput fluctuated ~11-60KB/s across repeated requests, and one plain
# download reported HTTP 200 success while delivering only 1,055,583 of
# 2,654,060 declared bytes (per the response's own Content-Disposition
# size= parameter) -- no error anywhere in that request. _get() below
# explicitly checks the downloaded byte count against that declared size
# and raises (triggering a retry) on a mismatch, since neither a timeout
# nor an exception would otherwise catch this.

from __future__ import annotations

import calendar
import datetime
import io
import re
import threading
import time
import urllib.request

import pdfplumber

from .base import Connector

CATEGORY_URL = "https://budgetoffice.gov.ng/index.php/resources/internal-resources/reports/quarterly-budget-implementation"

_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
_DATE_RE = re.compile(r"as at\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})", re.IGNORECASE)
_SIZE_RE = re.compile(r"size=(\d+)")
_NUMBER_RE = re.compile(r"\(?-?\d[\d,]*\.\d+\)?")
_YEAR_CATEGORY_RE = re.compile(
    r'href="(/index\.php/resources/internal-resources/reports/quarterly-budget-implementation/([0-9]{4})[a-z0-9-]*)"',
    re.IGNORECASE,
)
_DOWNLOAD_LINK_RE = re.compile(r'href="(/index\.php/[a-z0-9/_-]+/download)"', re.IGNORECASE)


def _get_once(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": "npedata-collector/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        disposition = resp.headers.get("Content-Disposition", "")
    size_match = _SIZE_RE.search(disposition)
    if size_match and len(raw) != int(size_match.group(1)):
        raise ValueError(f"truncated download: got {len(raw)} bytes, server declared {size_match.group(1)}")
    return raw


def _get(url: str, timeout: float = 300.0, attempts: int = 3, backoff: float = 15.0) -> bytes:
    """Hard per-attempt timeout via an abandoned daemon thread (this
    server's confirmed throughput can drop to ~11KB/s, hence the much
    larger default timeout than the other connectors tonight), plus a
    backoff retry, and a byte-count-vs-declared-size check inside
    _get_once for the silent-truncation failure mode confirmed on this
    specific server.

    Confirmed live: urlopen's timeout bounds only each individual socket
    read, not the whole response -- a large file trickling in just under
    that per-read threshold can run unbounded. A ThreadPoolExecutor can't
    fix this: its "with" block calls shutdown(wait=True) on exit, which
    blocks for the stuck thread to finish anyway, even after
    future.result(timeout=...) gives up, defeating the retry entirely (a
    real ~45-minute hang on one document reproduced this exact thing). A
    bare daemon thread is simply abandoned on timeout -- it may keep
    reading in the background until the process exits, but it no longer
    blocks this function or the retry loop."""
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


def _iter_resources(start_year: int = 2018):
    """Yields every quarterly Budget Implementation Report download URL,
    discovered by first finding every year sub-category (back to 2009),
    then every /download link on each year's page.

    Reports before the "Table 3.9: FGN Budget Expenditure and Fiscal
    Account" format existed can never be parsed by this connector, so
    start_year skips them rather than spending this confirmed slow/flaky
    server's time -- and every collector run's -- on documents guaranteed
    to fail the table-finder. Confirmed live via a full dry run: not one
    2015, 2016 or 2017 document (10 total) produced a usable revenue/
    deficit pair -- 2016-12-31 found the table but failed the row match,
    everything else found no table at all -- while every 2018 quarter
    parsed cleanly. The default moved from 2015 to 2018 on that evidence."""
    html = _get(CATEGORY_URL).decode("utf-8", errors="replace")
    matches = sorted(set(_YEAR_CATEGORY_RE.findall(html)), key=lambda m: m[0])
    for year_path, year in matches:
        if int(year) < start_year:
            continue
        try:
            year_html = _get(f"https://budgetoffice.gov.ng{year_path}").decode("utf-8", errors="replace")
        except Exception:
            continue
        for download_path in sorted(set(_DOWNLOAD_LINK_RE.findall(year_html))):
            yield f"https://budgetoffice.gov.ng{download_path}"


def _find_table_page(pdf):
    """The "LIST OF TABLES" table-of-contents page also mentions "Table
    3.9" and "expenditure and fiscal" in its entry title, so a text match
    alone isn't enough -- the real table page is the one that actually
    has an extractable table."""
    for page in pdf.pages:
        text = page.extract_text() or ""
        lower = text.lower()
        if "table 3.9" in lower and "expenditure and fiscal" in lower and page.extract_tables():
            return page, text
    return None, None


def _parse_number(raw: str) -> float | None:
    raw = raw.strip()
    if not raw or raw == "-":
        return None
    negative = raw.startswith("(") and raw.endswith(")")
    cleaned = raw.strip("()").replace(",", "").replace(" ", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return -value if negative else value


def _parse_bir_document(raw: bytes):
    """Returns (obs_date, revenue_actual, deficit_actual), any of which may
    be None if that piece couldn't be found -- never guessed."""
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        page, text = _find_table_page(pdf)
        if page is None:
            return None, None, None

        date_match = _DATE_RE.search(text)
        if not date_match:
            return None, None, None
        month_name, year = date_match.group(1), int(date_match.group(2))
        month = next((i for i, m in enumerate(_MONTHS, start=1) if m.lower() == month_name.lower()), None)
        if month is None:
            return None, None, None
        last_day = calendar.monthrange(year, month)[1]
        obs_date = datetime.date(year, month, last_day).isoformat()

        tables = page.extract_tables()
        if not tables:
            return obs_date, None, None
        revenue, deficit = _select_revenue_and_deficit(tables[0])
        return obs_date, revenue, deficit


def _select_revenue_and_deficit(rows):
    """Revenue is always the first lettered row (S/No == "A"); Fiscal
    Deficit always has "deficit" in its label -- the only two headline
    metrics confirmed robust against this table's row-label drift across
    years. Column 6 (0-indexed) is always the current-quarter actual
    value regardless of header-text differences between years."""
    revenue = None
    deficit = None
    for row in rows:
        cells = [str(c).strip() if c is not None else "" for c in row]
        if len(cells) < 7:
            continue
        if cells[0] == "A" and revenue is None:
            revenue = _parse_number(cells[6])
        elif "deficit" in cells[1].lower() and deficit is None:
            deficit = _parse_number(cells[6])
    return revenue, deficit


class BudgetOfficeConnector(Connector):
    name = "budget_office"
    source_label = "Budget Office of the Federation"

    def fetch(self, start_year: int = 2018):
        # Audit #90: a bare "except Exception: continue" per document with no
        # count or log meant a systematic break (e.g. the table moving or
        # being retitled) would look identical to "legitimately no new data"
        # -- the run would just silently yield fewer rows with no signal why.
        seen = skipped = 0
        for url in _iter_resources(start_year=start_year):
            seen += 1
            try:
                raw = _get(url)
                obs_date, revenue, deficit = _parse_bir_document(raw)
            except Exception:
                skipped += 1
                continue
            if obs_date is None:
                skipped += 1
                continue
            if revenue is not None:
                yield {
                    "indicator_id": "budgetoffice_revenue_actual",
                    "obs_date": obs_date,
                    "value": revenue,
                    "source": "Budget Office",
                }
            if deficit is not None:
                yield {
                    "indicator_id": "budgetoffice_fiscal_deficit_actual",
                    "obs_date": obs_date,
                    "value": deficit,
                    "source": "Budget Office",
                }
        if skipped:
            print(f"[{self.name}] skipped {skipped} of {seen} resources (fetch/parse errors)")
