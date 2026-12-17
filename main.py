# NPEDATA - Nigerian Public Economic Data Aggregation and Analytics Platform
# FastAPI Open API backend.
#
# Copyright 2026 Taoheed Abdulmanan Olaosebikan. All original code by the author.
#
# Licensed under the Apache License, Version 2.0; see the LICENSE and NOTICE
# files distributed with this work. You may obtain a copy of the License at
# http://www.apache.org/licenses/LICENSE-2.0
#
# Authorship provenance fingerprint (see PROVENANCE.json):
#   3b191f211c44c1286fd5ec5cf9ddb867988c33da3ea228040c9a7b53226c6966
import csv
import io
import logging
import math
import os
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from supabase import Client, create_client

import ai_assistant
import forecasting
import validation
from hypermedia import API_LINKS, _base_url, _registered_api_v1_paths, hypermedia
from indicators_config import INDICATORS

logger = logging.getLogger("npedata")

app = FastAPI(
    title="Nigerian Public Economic Data API",
    description=("A free, open economic data API for Nigeria. 122 indicators from CBN, NBS and the "
                 "World Bank, with Holt-Winters forecasting, seasonal decomposition, lead/lag analysis, "
                 "a grounded AI assistant, and full HATEOAS. No authentication required by default."),
    version="1.1.0",
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])


# --- Optional API-key auth + per-IP rate limiting (opt-in via env) --------- #
# Both are OFF by default: with NPE_API_KEYS unset the API stays fully open, as
# it is today. Set a comma-separated NPE_API_KEYS to require an X-API-Key header
# on /api/v1 routes. NPE_RATE_LIMIT_PER_MIN caps requests per IP per minute.
#
# _rate_state only ever grew before this fix -- no eviction, no cap. Combined
# with the old --forwarded-allow-ips="*" (removed; see render.yaml/Procfile),
# a caller could claim a fresh fake IP on every request, turning this into an
# unbounded-memory primitive rather than just a bypassed limit. Even with
# that spoofing vector closed, many genuinely distinct real clients can
# still grow this dict over the life of a long-running process, so it's
# bounded unconditionally: a periodic sweep drops stale entries, and a hard
# cap resets the whole table as a last resort if growth ever outpaces the
# sweep (a brief false reset of everyone's count, not a memory leak).
_rate_state: dict = {}
_rate_lock = threading.Lock()
_rate_last_sweep = 0.0
_RATE_SWEEP_INTERVAL = 60.0   # how often to look for stale entries
_RATE_STALE_AFTER = 120.0    # 2x the rate-limit window
_RATE_STATE_MAX_ENTRIES = 50_000  # last-resort safety valve between sweeps


def _sweep_rate_state(now: float) -> None:
    global _rate_last_sweep
    if len(_rate_state) > _RATE_STATE_MAX_ENTRIES:
        _rate_state.clear()
        _rate_last_sweep = now
        return
    if now - _rate_last_sweep < _RATE_SWEEP_INTERVAL:
        return
    for ip in [k for k, (window_start, _) in _rate_state.items() if now - window_start > _RATE_STALE_AFTER]:
        del _rate_state[ip]
    _rate_last_sweep = now


def _allowed_keys() -> set:
    return {k.strip() for k in os.environ.get("NPE_API_KEYS", "").split(",") if k.strip()}


def _rate_limit_per_min() -> int:
    try:
        return int(os.environ.get("NPE_RATE_LIMIT_PER_MIN", "120") or 0)
    except ValueError:
        return 120


# /api/v1/ask calls a funded, pay-per-token external API (Anthropic) --
# unlike every other endpoint here, each request costs real money, not
# just CPU/DB time. It used to share the generic 120/min limit above with
# every read-only endpoint, which is not a cost control at all: 120
# Anthropic calls/minute, sustained, is a real bill. This is its own,
# much stricter bucket (reusing the same sweep machinery via a prefixed
# key), separately configurable so it can be tightened further without
# touching the general API's rate limit.
def _ask_rate_limit_per_min() -> int:
    try:
        return int(os.environ.get("NPE_ASK_RATE_LIMIT_PER_MIN", "5") or 0)
    except ValueError:
        return 5


# CSV upload endpoints (validate/ingest) call `await file.read()` with no
# size cap. Starlette's multipart form parser buffers the *entire* body
# into the UploadFile (spooling to disk past its internal threshold)
# before our handler ever runs, so bounding what we read afterward doesn't
# stop an attacker from first making the process spool an arbitrarily
# large body. The only point early enough to reject an oversized upload is
# before Starlette parses the body at all -- i.e. here, from the
# declared Content-Length, in middleware.
_MAX_CSV_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MiB: generous for an observations CSV
_CSV_UPLOAD_PATHS = {"/api/v1/validate/csv", "/api/v1/ingest/csv"}


@app.middleware("http")
async def gate(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/v1"):
        limit = _rate_limit_per_min()
        if limit > 0:
            ip = request.client.host if request.client else "?"
            now = time.time()
            with _rate_lock:
                _sweep_rate_state(now)
                window_start, count = _rate_state.get(ip, (now, 0))
                if now - window_start >= 60:
                    window_start, count = now, 0
                count += 1
                _rate_state[ip] = (window_start, count)
            if count > limit:
                return JSONResponse(status_code=429,
                                    content={"detail": "Rate limit exceeded. Please slow down and retry shortly."})
        if path == "/api/v1/ask":
            ask_limit = _ask_rate_limit_per_min()
            if ask_limit > 0:
                ip = request.client.host if request.client else "?"
                ask_key = ("ask", ip)
                now = time.time()
                with _rate_lock:
                    _sweep_rate_state(now)
                    window_start, count = _rate_state.get(ask_key, (now, 0))
                    if now - window_start >= 60:
                        window_start, count = now, 0
                    count += 1
                    _rate_state[ask_key] = (window_start, count)
                if count > ask_limit:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": f"/api/v1/ask is limited to {ask_limit} requests/min "
                                            f"(it calls a paid external API) -- please slow down."},
                    )
        keys = _allowed_keys()
        if keys and request.headers.get("x-api-key") not in keys:
            return JSONResponse(status_code=401,
                                content={"detail": "Missing or invalid API key. Send it in the X-API-Key header."})
        if path in _CSV_UPLOAD_PATHS:
            content_length = request.headers.get("content-length")
            try:
                too_big = content_length is None or int(content_length) > _MAX_CSV_UPLOAD_BYTES
            except ValueError:
                too_big = True
            if too_big:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Upload too large or missing Content-Length. "
                                        f"Limit is {_MAX_CSV_UPLOAD_BYTES} bytes."},
                )
        # Validate date params up front so a malformed value returns a clean 422
        # instead of reaching the database and surfacing a 500.
        for param in ("start", "end"):
            val = request.query_params.get(param)
            if val is not None:
                try:
                    date.fromisoformat(val)
                except ValueError:
                    return JSONResponse(status_code=422,
                                        content={"detail": f"Invalid '{param}' date. Use ISO format YYYY-MM-DD."})
    response = await call_next(request)
    # Let browsers and CDNs cache successful GET reads briefly - cheap protection
    # for the free tier under traffic. Data refreshes at most a few times a day.
    if request.method == "GET" and path.startswith("/api/v1") and response.status_code == 200:
        response.headers.setdefault("Cache-Control", "public, max-age=300")
    # Security headers (audit #103/#140) -- this service is pure JSON (no HTML
    # it renders itself), so there's no XSS surface to add a CSP for beyond
    # /docs and /redoc, which load their own CDN assets and would break under
    # a strict default-src. X-Content-Type-Options/X-Frame-Options/HSTS are
    # safe everywhere and cost nothing.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if path not in ("/docs", "/redoc") and not path.startswith("/openapi"):
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'")
    return response

# Credentials read from the environment (Render dashboard / local .env). No
# hardcoded fallback: audit finding #1/#107 found this exact anon key
# hardcoded in 20+ files with RLS disabled on the tables it could write to.
# RLS is now on (see project/database/setup.sql's LOCKDOWN section) and this
# key is read-only going forward -- a missing env var should fail loudly,
# not silently resurrect a since-rotated key.
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]
# Demo-safe by default: ingestion endpoints validate and normalize but do not
# write to the live database unless this is explicitly enabled.
ALLOW_DATA_WRITES = os.environ.get("ALLOW_DATA_WRITES", "false").lower() == "true"
# The service-role key: the only credential allowed to write (see
# store_observation() below). Bypasses RLS/GRANTs entirely by design, so it
# is never the same key as SUPABASE_KEY above and never has a hardcoded
# fallback. Writes are silently disabled (demo-safe) if this isn't set, even
# when ALLOW_DATA_WRITES=true.
SUPABASE_SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_KEY")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
supabase_write: Client | None = (
    create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY) if SUPABASE_SERVICE_KEY else None
)
# What store_observation() actually does, not just what was asked for: a
# truthful status flag for the endpoints below that report it externally.
# ALLOW_DATA_WRITES=true with no service key configured is still demo-safe
# in practice, and callers checking this flag deserve to know that.
WRITES_ACTUALLY_ENABLED = ALLOW_DATA_WRITES and supabase_write is not None

# Metadata for the indicators exposed as single time series through the
# analytics/export/ingestion endpoints below -- INDICATORS itself is
# imported at the top of this file (audit #78: moved out to
# indicators_config.py, see that file for why).


class ObservationIn(BaseModel):
    indicator_id: str = Field(..., examples=["inflation"])
    obs_date: date = Field(..., examples=["2025-01-01"])
    value: float = Field(..., allow_inf_nan=False, examples=[34.8])
    source: str = Field(default="MANUAL", max_length=20, examples=["MANUAL"])


# ── In-process TTL cache ──────────────────────────────────────────────
# The API is read-heavy over a dataset that only changes when a new
# snapshot is ingested, so identical queries within a short window
# (e.g. /multicurrency's 33 series, or repeated dashboard hits) do not
# need a Supabase round-trip each time. 5-minute TTL bounds staleness;
# the size cap keeps it a cache rather than a leak. Verified live:
# /multicurrency dropped from ~5.4s to sub-second on repeat requests.
_CACHE: dict = {}
_CACHE_TTL_SECONDS = 300
_CACHE_MAX_KEYS = 512


def _cache_get(key):
    hit = _CACHE.get(key)
    if hit is None:
        return None
    ts, data = hit
    if time.time() - ts > _CACHE_TTL_SECONDS:
        _CACHE.pop(key, None)
        return None
    return data


def _cache_put(key, data):
    if len(_CACHE) >= _CACHE_MAX_KEYS:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = (time.time(), data)


def _cached_holt_winters(values, m: int, periods: int, ci: float = 0.95):
    """Audit #8: holt_winters() grid-searches 9 alpha/beta values (and 9
    gamma values when seasonal) = up to 729 combinations, re-run from
    scratch on every /forecast and /analytics call even for the exact same
    series/params within the existing 5-minute TTL window that fetch()
    already benefits from. Key on the actual inputs (not the query's
    start/end/indicator_id) so this is correct regardless of how two
    different requests arrived at the same values/m/periods/ci."""
    key = ("hw", tuple(values), m, periods, round(ci, 6))
    cached = _cache_get(key)
    if cached is not None:
        return cached
    result = forecasting.holt_winters(values, m, periods, ci=ci)
    _cache_put(key, result)
    return result


_PAGE_SIZE = 1000


def _paginate(make_request, page_size: int = _PAGE_SIZE):
    """Accumulate every row from a paginated query/RPC call. This Supabase
    project caps a single response at page_size rows regardless of how the
    query is built -- confirmed live: a 3,997-row indicator (the daily oil
    series) was silently truncated to 1,000, with `latest` landing on a
    2024 date because the cutoff happens after ascending sort, dropping the
    newest rows, not the oldest. `make_request` must return a FRESH
    query/RPC builder each call (e.g. a lambda), since .range() is applied
    to -- and consumes -- one builder per page."""
    rows = []
    offset = 0
    while True:
        page = make_request().range(offset, offset + page_size - 1).execute().data or []
        rows.extend(page)
        if len(page) < page_size:
            break
        offset += page_size
    return rows


def _resolve_end(end):
    """None means "through today" -- never a hardcoded date that goes
    stale. (#37: ~20 endpoints used to default end to a literal
    2026-12-31, silently truncating data added after that date.)"""
    return end if end is not None else date.today().isoformat()


def _resolve_start(start):
    """None means "from the beginning of whatever exists" (audit #123):
    /api/v1/export/{id} defaulted start to a single universal 2020-01-01
    for all 493 indicators, even ones whose real history goes back to
    1960/1981/2002/2005 -- so the site's own "Download CSV" buttons, which
    never pass ?start=, silently truncated most of the historical data on
    the exact pages they sit on (e.g. financial_statement.html advertises
    "1960-2012" data whose CSV export came back empty, since 2020-01-01 is
    after that entire range). Mirrors _resolve_end's None-means-unbounded
    pattern, using validation.py's own earliest-plausible-date sentinel
    rather than inventing a second one."""
    return start if start is not None else validation.MIN_PLAUSIBLE_DATE.isoformat()


def fetch(indicator_id, start="2020-01-01", end=None):
    end = _resolve_end(end)
    key = ("series", indicator_id, start, end)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    data = _paginate(lambda: supabase.table("observations").select("obs_date,value,source")
                      .eq("indicator_id", indicator_id).gte("obs_date", start).lte("obs_date", end).order("obs_date"))
    _cache_put(key, data)
    return data


def latest(indicator_id):
    key = ("latest", indicator_id)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    res = supabase.table("observations").select("obs_date,value,source").eq("indicator_id", indicator_id).order("obs_date", desc=True).limit(1).execute()
    row = res.data[0] if res.data else None
    _cache_put(key, row)
    return row


def fetch_as_of(indicator_id, as_of: datetime | None = None):
    """The Rater's input: an indicator's full history reconstructed from the
    Ledger as it stood at `as_of` (default: now). Always the indicator's whole
    lifetime, not a caller-chosen start/end window -- percentile rank and
    move-significance are statements about where a value sits in its own full
    track record, not about an arbitrary slice of it."""
    as_of = as_of or datetime.now(timezone.utc)
    key = ("vintage", indicator_id, as_of.strftime("%Y-%m-%dT%H:%M"))
    cached = _cache_get(key)
    if cached is not None:
        return cached
    rpc_rows = _paginate(lambda: supabase.rpc("observations_as_of", {
        "p_indicator_id": indicator_id,
        "p_as_of": as_of.isoformat(),
    }))
    data = [{"obs_date": str(r["obs_date"]), "value": float(r["value"])} for r in rpc_rows]
    _cache_put(key, data)
    return data


def require_indicator(indicator_id: str):
    if indicator_id not in INDICATORS:
        allowed = ", ".join(INDICATORS.keys())
        raise HTTPException(status_code=404, detail=f"Unknown indicator. Use one of: {allowed}")
    return INDICATORS[indicator_id]


def require_concept(concept: str):
    """The Reconciler: indicators from different institutions, hand-tagged as
    describing the same real-world concept via indicators.concept. Manually
    curated, never inferred -- ambiguity tolerance here is zero."""
    rows = supabase.table("indicators").select("id,name,source").eq("concept", concept).execute().data
    for row in rows:
        row["frequency"] = INDICATORS.get(row["id"], {}).get("frequency")
    if not rows:
        known_rows = supabase.table("indicators").select("concept").execute().data
        known = sorted({r["concept"] for r in known_rows if r["concept"]})
        raise HTTPException(status_code=404, detail=f"Unknown concept. Use one of: {', '.join(known)}")
    return rows


def reconcile_concept(concept: str):
    """For a concept, fetch every member indicator's full vintage-correct
    history, align by exact obs_date, and report the disagreement at each
    shared date -- never a winner, never an average."""
    members = require_concept(concept)
    series = {m["id"]: {r["obs_date"]: r["value"] for r in fetch_as_of(m["id"])} for m in members}
    common = sorted(set.intersection(*(set(s) for s in series.values())))
    if not common:
        ids = ", ".join(series)
        raise HTTPException(status_code=422, detail=f"No overlapping obs_date values between: {ids}")

    rows = []
    for d in common:
        values = {iid: series[iid][d] for iid in series}
        vals = list(values.values())
        rows.append({
            "obs_date": d,
            "values": values,
            "spread": {
                "max_minus_min": round(max(vals) - min(vals), 4),
                # Only well-defined for exactly two sources -- |a-b| is ambiguous
                # (which minus which?) once a third source joins the concept.
                "absolute": round(abs(vals[0] - vals[1]), 4) if len(vals) == 2 else None,
            },
        })
    return members, rows


def add_months(value: date, months: int) -> date:
    month = value.month - 1 + months
    year = value.year + month // 12
    month = month % 12 + 1
    day = min(value.day, 28)
    return date(year, month, day)


def add_periods(value: date, frequency: str, periods_n: int) -> date:
    """Advance `value` by `periods_n` real periods of the given frequency.

    Audit #43: forecast dates used to always step by meta["period_months"]
    months regardless of frequency -- for a daily series like
    exchange_rate (period_months=1, kept at 1 to describe cadence for
    other purposes, not forecast stepping) this meant each forecast step
    jumped a full month into the future while claiming to be the next
    daily point. Step by the frequency's own real unit instead."""
    freq = (frequency or "").lower()
    if freq == "daily":
        return value + timedelta(days=periods_n)
    if freq == "weekly":
        return value + timedelta(weeks=periods_n)
    if freq == "quarterly":
        return add_months(value, periods_n * 3)
    if freq == "annual":
        return add_months(value, periods_n * 12)
    return add_months(value, periods_n)


def store_observation(payload: ObservationIn, commit: bool = False):
    require_indicator(payload.indicator_id)
    row = {
        "indicator_id": payload.indicator_id,
        "obs_date": payload.obs_date.isoformat(),
        "value": round(float(payload.value), 4),
        "source": payload.source.upper(),
    }

    if not commit or not ALLOW_DATA_WRITES or supabase_write is None:
        row["action"] = "validated"
        row["committed"] = False
        row["note"] = "Demo-safe mode: row normalized but not written to the live database."
        return row

    # The Ledger: record this value as a permanent vintage *before* touching
    # observations. If this insert fails, the exception propagates and
    # observations is never written -- the two tables never drift apart.
    # Uses supabase_write (service-role key), not the read-only anon client --
    # anon has no write grant on either table as of the LOCKDOWN migration.
    supabase_write.table("observation_vintages").insert({
        "indicator_id": row["indicator_id"],
        "obs_date": row["obs_date"],
        "value": row["value"],
        "source": row["source"],
    }).execute()

    existing = (
        supabase_write.table("observations")
        .select("id")
        .eq("indicator_id", row["indicator_id"])
        .eq("obs_date", row["obs_date"])
        .limit(1)
        .execute()
    )

    if existing.data:
        supabase_write.table("observations").update({
            "value": row["value"],
            "source": row["source"],
        }).eq("indicator_id", row["indicator_id"]).eq("obs_date", row["obs_date"]).execute()
        row["action"] = "updated"
    else:
        supabase_write.table("observations").insert(row).execute()
        row["action"] = "inserted"

    row["committed"] = True
    return row


def _rater_context(indicator_id: str) -> dict:
    """The Rater: disclosed statistics on the indicator's full vintage-correct
    history (never the requested start/end window - percentile rank and
    move-significance describe where a value sits in its whole track record,
    not an arbitrary slice of it, and this must hold even when that window
    has no data of its own -- several historical CBN series added this
    session have their entire real history outside the default 2020-2026
    window). Isolated in its own try/except: a Ledger/RPC hiccup must
    degrade this one field, not take down trend/forecast/anything else."""
    try:
        vintage_values = [p["value"] for p in fetch_as_of(indicator_id)]
        refusal = forecasting.insufficient_history(len(vintage_values))
        return refusal if refusal else {
            "percentile_rank": forecasting.percentile_rank(vintage_values),
            "z_score": forecasting.z_score(vintage_values),
            "move_significance": forecasting.move_significance(vintage_values),
        }
    except Exception:
        return {"error": "context temporarily unavailable"}


def analytics_for(indicator_id: str, start: str, end: str | None, periods: int):
    meta = require_indicator(indicator_id)
    rows = fetch(indicator_id, start, end)
    points = [{"obs_date": row["obs_date"], "value": float(row["value"])} for row in rows]

    if not points:
        return {
            "indicator_id": indicator_id,
            "indicator": meta["name"],
            "unit": meta["unit"],
            "data_points": 0,
            "message": "No observations found for the selected period.",
            "forecast": [],
            "context": _rater_context(indicator_id),
        }

    values = [point["value"] for point in points]
    latest_point = points[-1]
    previous = points[-2] if len(points) > 1 else None
    previous_change = None
    if previous:
        change = latest_point["value"] - previous["value"]
        previous_change = {
            "absolute": round(change, 4),
            "percent": round((change / previous["value"]) * 100, 2) if previous["value"] else None,
        }

    latest_date = datetime.strptime(latest_point["obs_date"], "%Y-%m-%d").date()
    try:
        prior_year_target = latest_date.replace(year=latest_date.year - 1)
    except ValueError:
        # Audit #41: Feb 29 has no same-day match in a non-leap prior year
        # -- .replace() raised ValueError here, turning into an unhandled
        # 500. Fall back to Feb 28, same convention used for leap-day
        # anniversaries generally.
        prior_year_target = latest_date.replace(month=2, day=28, year=latest_date.year - 1)
    # Audit #41: an exact string match on the one-year-prior date went
    # empty for any series without an observation on that literal day
    # (daily series skip weekends/holidays, so the date a year ago often
    # isn't a trading day at all). Use the nearest observation within a
    # week instead -- still "one year ago", not a different season, and
    # narrower than a monthly series' own ~30-day spacing so it can't
    # accidentally match an adjacent month.
    candidates = []
    for point in points:
        delta_days = abs((datetime.strptime(point["obs_date"], "%Y-%m-%d").date() - prior_year_target).days)
        if delta_days <= 7:
            candidates.append((delta_days, point))
    prior_year = min(candidates, key=lambda pair: pair[0])[1] if candidates else None
    yoy_change = None
    if prior_year:
        change = latest_point["value"] - prior_year["value"]
        yoy_change = {
            "comparison_date": prior_year["obs_date"],
            "absolute": round(change, 4),
            "percent": round((change / prior_year["value"]) * 100, 2) if prior_year["value"] else None,
        }

    n = len(values)
    slope = 0.0
    if n > 1:
        # Audit #96: regressing on the row index (0, 1, 2, ...) silently
        # assumes every observation is evenly spaced. It isn't -- daily
        # series skip weekends/holidays, collectors backfill gaps, and
        # some series change cadence mid-history (#20) -- so the fitted
        # slope used to be systematically wrong (and "slope_per_period"
        # meant a different amount of real time depending on where in the
        # series a gap fell). Regress on each observation's real elapsed
        # time instead, then convert back to "per period" using this
        # series' own median gap (the same measure #47's /leadlag already
        # reports), so the unit stays what the API promises.
        obs_dates = [datetime.strptime(p["obs_date"], "%Y-%m-%d").date() for p in points]
        first_date = obs_dates[0]
        xs = [(d - first_date).days for d in obs_dates]
        mean_x = sum(xs) / n
        mean_y = sum(values) / n
        numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values, strict=False))
        denominator = sum((x - mean_x) ** 2 for x in xs)
        slope_per_day = numerator / denominator if denominator else 0.0
        gaps = sorted(b - a for a, b in zip(xs, xs[1:], strict=False) if b > a)
        median_gap_days = gaps[len(gaps) // 2] if gaps else 1
        slope = slope_per_day * median_gap_days

    # Holt-Winters (additive) forecast with prediction intervals, replacing the
    # old straight-line projection. Seasonal period is inferred from frequency;
    # short series fall back to Holt's linear trend automatically.
    #
    # Audit #43: "policy decision" series (MPR) only change at irregular MPC
    # meeting dates set by committee vote, not on any fixed real-time
    # cadence -- there's no "next period" for a continuous-time trend model
    # to project onto. Rather than fabricate a number with a misleadingly
    # precise forecast date, forecasting is skipped for this frequency and
    # the reason is reported instead of an empty list with no explanation.
    forecast = []
    forecast_skipped_reason = None
    if meta["frequency"] == "policy decision":
        forecast_skipped_reason = ("Forecasting is not meaningful for this series: MPR only changes at "
                                    "irregular MPC meeting dates, not on a fixed time interval.")
    else:
        m = forecasting.season_length_for(meta["frequency"])
        hw = _cached_holt_winters(values, m, periods)
        for entry in hw["forecast"]:
            projected_date = add_periods(latest_date, meta["frequency"], entry["step"])
            forecast.append({
                "obs_date": projected_date.isoformat(),
                "value": entry["value"],
                "lower_95": entry["lower"],
                "upper_95": entry["upper"],
                "method": hw["method"],
            })

    # Audit #42: a fixed +/-0.05 threshold on the raw slope ignores the
    # series' own scale -- meaningless noise for a billions-of-naira
    # balance-sheet series (always "stable"), over-sensitive for a
    # single-digit interest-rate series. Threshold on the slope relative
    # to the series' own mean magnitude instead, so the call is scale-aware
    # across indicators with wildly different units.
    mean_abs = sum(abs(v) for v in values) / n if n else 0.0
    relative_slope = slope / mean_abs if mean_abs else slope
    direction = "stable"
    if relative_slope > 0.005:
        direction = "rising"
    elif relative_slope < -0.005:
        direction = "falling"

    context = _rater_context(indicator_id)

    return {
        "indicator_id": indicator_id,
        "indicator": meta["name"],
        "unit": meta["unit"],
        "frequency": meta["frequency"],
        "data_points": n,
        "latest": latest_point,
        "previous_change": previous_change,
        "year_over_year_change": yoy_change,
        "trend": {"direction": direction, "slope_per_period": round(slope, 4)},
        "forecast": forecast,
        "forecast_model": {
            "method": hw["method"],
            "seasonal": hw["seasonal"],
            "season_length": hw["season_length"],
            "params": hw["params"],
            "residual_std_error": hw["residual_std_error"],
            "confidence": hw["confidence"],
        } if forecast_skipped_reason is None else None,
        "forecast_skipped_reason": forecast_skipped_reason,
        "context": context,
    }


_thread_local = threading.local()


def _thread_client() -> Client:
    """The module-level `supabase` client's HTTP/2 connection is not safe to
    call from multiple threads at once (verified: concurrent calls raised
    'RuntimeError: deque mutated during iteration' inside h2/hpack). Each
    worker thread gets its own client instead."""
    if not hasattr(_thread_local, "client"):
        _thread_local.client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _thread_local.client


def fetch_parallel(indicator_ids, start, end):
    """Fetch many indicator_id series concurrently instead of one Supabase
    round trip at a time. Verified live: /api/v1/multicurrency looping
    sequentially over 33 indicator_ids (11 currencies x 3 rate types) took
    ~9s; this cuts it to ~2-3s. Concurrency is capped at 5 — Supabase's
    PostgREST gateway terminates the HTTP/2 connection under higher
    simultaneous load (httpx.RemoteProtocolError), verified under load test."""
    end = _resolve_end(end)
    def _one(ind):
        key = ("series", ind, start, end)
        cached = _cache_get(key)
        if cached is not None:
            return ind, cached
        client = _thread_client()
        data = _paginate(lambda: client.table("observations").select("obs_date,value,source")
                          .eq("indicator_id", ind).gte("obs_date", start).lte("obs_date", end).order("obs_date"))
        _cache_put(key, data)
        return ind, data
    with ThreadPoolExecutor(max_workers=min(len(indicator_ids), 5)) as executor:
        return dict(executor.map(_one, indicator_ids))


# HATEOAS hypermedia helpers (audit #78: moved to hypermedia.py).
@app.get("/")
@app.head("/")
def root(request: Request):
    return {
        "name": "Nigerian Public Economic Data API",
        "version": app.version,
        "docs": "/docs",
        "dashboard": "https://antd-cr7.github.io/nigerian-dashboard",
        "endpoints": _registered_api_v1_paths(app),
        "data_writes_enabled": WRITES_ACTUALLY_ENABLED,
        "_links": hypermedia(request, "/", related=list(API_LINKS)),
    }


@app.get("/api/v1")
def api_v1_index(request: Request):
    """about.html and other docs link here as the API's base URL (audit
    #51/#104); it previously 404'd since no route existed at this exact
    path. Returns the same index as root(), not a redirect, so the link
    itself resolves to something useful."""
    return root(request)


LLMS_TXT = """# NPEDATA — Nigerian Public Economic Data Aggregation and Analytics Platform with Open API

## Summary
NPEDATA aggregates Nigerian public economic data from the Central Bank of Nigeria (CBN), the National
Bureau of Statistics (NBS), and the World Bank into one interactive dashboard, with a free, open,
no-authentication REST API for programmatic and AI-agent access. Open-source, built and maintained
by a single developer. Author: Taoheed Abdulmanan Olaosebikan.

Scope is strictly Nigeria — no other countries' data is included.

## Links
- Live dashboard (primary): https://antd-cr7.github.io/nigerian-dashboard
- Live dashboard (mirror, Cloudflare Pages): https://npedata.pages.dev
- Open API base URL: https://npedata-api.onrender.com
- Source code: https://github.com/ANTD-CR7/nigerian-dashboard
- API status / data freshness: https://antd-cr7.github.io/nigerian-dashboard/status.html

## Open API
Base URL: https://npedata-api.onrender.com
Auth: none. CORS: open. Format: JSON. Every JSON response includes a HATEOAS `_links` block
(Richardson Maturity Model Level 3) so the whole API is navigable from the root.

Read endpoints (GET, all under /api/v1/): /summary, /gdp, /inflation, /exchange-rate, /interest-rate,
/fx-reserves, /currency-circulation, /nfem, /multicurrency, /gdp-sectors, /cbn-balance-sheet, /analytics,
/analytics/{indicator_id} (trend + Holt-Winters forecast), /forecast/{indicator_id} (Holt-Winters with
an approximate 95% range), /decompose/{indicator_id} (seasonal decomposition), /leadlag (lead/lag
cross-correlation), /reconcile (which concepts have more than one institution's figure tracked),
/reconcile/{concept} (where two institutions disagree on the same concept, at every shared date --
never a winner, never an average), /coverage, /export/{indicator_id} (CSV).
Most accept optional start/end date query params (ISO 8601). Interactive docs at /docs.

A demo-safe data-ingestion path also exists (POST /api/v1/observations, /api/v1/ingest/csv): rows are
always validated and normalized, but only written to the live database when the server-side
ALLOW_DATA_WRITES flag is enabled (disabled by default).

## AI Agent Access
A Model Context Protocol (MCP) server is available at /mcp-server in the source repository, exposing
every endpoint above as a read-only tool for Claude Desktop, Cursor, and other MCP-compatible clients.

## License / Usage
Free for research, academic, and development use. Informational and educational purposes only —
not financial advice. For official figures, refer directly to the CBN, NBS, and World Bank.
"""


@app.get("/llms.txt", response_class=PlainTextResponse)
def llms_txt():
    return LLMS_TXT


@app.get("/api/v1/summary")
def get_summary(request: Request):
    return {"gdp_growth": latest("gdp_growth"), "inflation": latest("inflation"), "exchange_rate": latest("exchange_rate"), "mpr": latest("mpr"), "fx_reserves": latest("fx_reserves"), "source": "CBN, NBS, World Bank",
            "_links": hypermedia(request, "/api/v1/summary", related=["gdp", "inflation", "exchange_rate", "interest_rate", "fx_reserves", "coverage"])}


@app.get("/api/v1/gdp")
def get_gdp(request: Request, start: str | None = Query(default="2020-01-01"), end: str | None = Query(default=None)):
    return {"gdp_growth": fetch("gdp_growth", start, end), "gdp_usd": fetch("gdp_usd", start, end), "unit": "Percent and USD Billions", "source": "NBS and World Bank",
            "_links": hypermedia(request, "/api/v1/gdp", indicator="gdp_growth", related=["summary", "gdp_sectors", "coverage"])}


@app.get("/api/v1/inflation")
def get_inflation(request: Request, start: str | None = Query(default="2020-01-01"), end: str | None = Query(default=None)):
    # Audit #118: "core" was pointed at inflation_core ("all items less farm
    # produce"), which isn't what NBS itself calls Core Inflation -- NBS's
    # own CPI report headlines "all items less farm produce AND energy" as
    # Core Inflation (verified against the official Dec 2024 report: NBS
    # states 29.28%, exactly matching inflation_core_energy; inflation_core
    # was 28.40%, a different, unlabelled series). Point "core" at the
    # series that actually matches NBS's own definition and published figure.
    return {"headline": fetch("inflation", start, end), "food": fetch("inflation_food", start, end), "core": fetch("inflation_core_energy", start, end), "unit": "Percent year-on-year", "source": "NBS CPI Report",
            "_links": hypermedia(request, "/api/v1/inflation", indicator="inflation", related=["summary", "coverage"])}


@app.get("/api/v1/exchange-rate")
def get_exchange_rate(request: Request, start: str | None = Query(default="2020-01-01"), end: str | None = Query(default=None)):
    return {"data": fetch("exchange_rate", start, end), "unit": "Naira per USD", "source": "CBN Official Rate",
            "_links": hypermedia(request, "/api/v1/exchange-rate", indicator="exchange_rate", related=["summary", "nfem", "multicurrency", "coverage"])}


@app.get("/api/v1/interest-rate")
def get_interest_rate(request: Request, start: str | None = Query(default="2020-01-01"), end: str | None = Query(default=None)):
    return {"data": fetch("mpr", start, end), "unit": "Percent", "source": "CBN Monetary Policy Committee",
            "_links": hypermedia(request, "/api/v1/interest-rate", indicator="mpr", related=["summary", "coverage"])}


@app.get("/api/v1/fx-reserves")
def get_fx_reserves(request: Request, start: str | None = Query(default="2020-01-01"), end: str | None = Query(default=None)):
    return {"gross": fetch("fx_reserves", start, end), "liquid": fetch("reserves_liquid", start, end), "blocked": fetch("reserves_blocked", start, end), "block_pct": fetch("reserves_block_pct", start, end), "unit": "USD Billions", "source": "CBN",
            "_links": hypermedia(request, "/api/v1/fx-reserves", indicator="fx_reserves", related=["summary", "cbn_balance_sheet", "coverage"])}


@app.get("/api/v1/currency-circulation")
def get_currency_circulation(request: Request, start: str | None = Query(default="2002-01-01"), end: str | None = Query(default=None)):
    return {"data": fetch("currency_circulation_full", start, end), "unit": "Naira Millions", "source": "CBN Statistical Bulletin",
            "_links": hypermedia(request, "/api/v1/currency-circulation", indicator="currency_circulation_full", related=["summary", "cbn_balance_sheet", "coverage"])}


@app.get("/api/v1/nfem")
def get_nfem(request: Request, start: str | None = Query(default="2024-12-01"), end: str | None = Query(default=None)):
    # Audit #22: deals_count is 0 on a majority of days (confirmed live
    # against CBN's own GetAllNFEM_Rates API, e.g. 2026-12-03 reports
    # noOfDeals=0 alongside a nonzero noOfDeals_InterBank and a
    # nfeM_Total_Turnover of 0.0000) -- a genuine NFEM-segment-specific
    # zero-deals/zero-turnover day CBN itself publishes, not a parser bug.
    fields = {
        "closing": "nfem_closing", "highest": "nfem_highest", "lowest": "nfem_lowest",
        "weighted_avg": "nfem_weighted_avg", "simple_avg": "nfem_simple_avg",
        "deals_count": "nfem_deals_count", "deals_count_interbank": "nfem_deals_count_interbank",
        "total_turnover": "nfem_total_turnover", "interbank_turnover": "nfem_interbank_turnover",
    }
    fetched = fetch_parallel(list(fields.values()), start, end)
    # Audit #124: every field used to be blanket-labelled "NGN per USD",
    # which is wrong for deals_count (a count) and turnover (plain USD).
    # Per-field units come from INDICATORS so this can't drift again.
    units = {k: INDICATORS[v]["unit"] for k, v in fields.items()}
    return {**{k: fetched[v] for k, v in fields.items()}, "units": units, "source": "CBN NFEM",
            "_links": hypermedia(request, "/api/v1/nfem", indicator="nfem_closing", related=["exchange_rate", "multicurrency", "coverage"])}


@app.get("/api/v1/multicurrency")
def get_multicurrency(request: Request, currency: str | None = Query(default=None), start: str | None = Query(default="2020-01-01"), end: str | None = Query(default=None)):
    currencies = ["usd", "gbp", "eur", "cny", "chf", "zar", "aed", "sar", "sdr", "cfa", "waua", "dkk", "jpy"]
    if currency and currency.lower() in currencies:
        currencies = [currency.lower()]
    rates = ["buying", "central", "selling"]
    fetched = fetch_parallel([f"{c}_{r}" for c in currencies for r in rates], start, end)
    return {"data": {c: {r: fetched[f"{c}_{r}"] for r in rates} for c in currencies}, "unit": "Naira per foreign currency unit", "source": "CBN",
            "_links": hypermedia(request, "/api/v1/multicurrency", related=["exchange_rate", "nfem", "coverage"])}


@app.get("/api/v1/gdp-sectors")
def get_gdp_sectors(request: Request, start: str | None = Query(default="2020-01-01"), end: str | None = Query(default=None)):
    """Audit #127: this only ever served 7 of what's now 57 real-GDP-by-
    sector series (/api/v1/gdp-real has the full, current breakdown this
    was one-time-seeded from). Kept for existing callers rather than
    removed -- a public, documented API endpoint disappearing is its own
    kind of breaking change -- but now says so in its own response
    instead of silently staying the only thing a new caller ever finds."""
    sectors = ["gdp_agriculture", "gdp_industry", "gdp_services", "gdp_manufacturing", "gdp_telecommunicationsAndInformationServices", "gdp_construction", "gdp_trade"]
    return {"data": {s: fetch(s, start, end) for s in sectors}, "unit": "Naira Billions, constant prices", "source": "NBS GDP Report",
            "deprecated": True,
            "deprecation_note": "Only 7 of 57 real-GDP-by-sector series. Use /api/v1/gdp-real for the full, current breakdown.",
            "_links": hypermedia(request, "/api/v1/gdp-sectors", related=["gdp", "coverage"], extra={"full_breakdown": "/api/v1/gdp-real"})}


@app.get("/api/v1/gdp-current-prices")
def get_gdp_current_prices(request: Request, start: str | None = Query(default="2010-01-01"), end: str | None = Query(default=None)):
    """Full GDP-by-sector breakdown at current (nominal) basic prices --
    distinct from /gdp-sectors, which is at constant prices."""
    ids = ["gdp_cp_agriculture", "gdp_cp_crop_production", "gdp_cp_livestock", "gdp_cp_forestry", "gdp_cp_fishing", "gdp_cp_industry", "gdp_cp_mining_and_quarrying", "gdp_cp_crude_petroleum_and_natural_gas", "gdp_cp_coal_mining", "gdp_cp_metal_ores", "gdp_cp_quarrying_and_other_minerals", "gdp_cp_manufacturing", "gdp_cp_oil_refining", "gdp_cp_cement", "gdp_cp_food_beverage_and_tobacco", "gdp_cp_textile_apparel_and_footwear", "gdp_cp_wood_and_wood_products", "gdp_cp_pulp_paper_and_paper_products", "gdp_cp_chemical_and_pharmaceutical_products", "gdp_cp_non_metallic_products", "gdp_cp_plastic_and_rubber_products", "gdp_cp_electrical_and_electronics", "gdp_cp_basic_metal_iron_and_steel", "gdp_cp_motor_vehicles_and_assembly", "gdp_cp_other_manufacturing", "gdp_cp_electricity_gas_steam_and_air_con", "gdp_cp_water_supply_sewage_waste", "gdp_cp_construction", "gdp_cp_services", "gdp_cp_trade", "gdp_cp_accommodation_and_food_services", "gdp_cp_transportation_and_storage", "gdp_cp_road_transport", "gdp_cp_rail_transport_and_pipelines", "gdp_cp_water_transport", "gdp_cp_air_transport", "gdp_cp_transport_services", "gdp_cp_post_and_courier_services", "gdp_cp_information_and_communication", "gdp_cp_telecommunications_and_information_services", "gdp_cp_publishing", "gdp_cp_motion_pictures_recording_music", "gdp_cp_broadcasting", "gdp_cp_arts_entertainment_and_recreation", "gdp_cp_finance_and_insurance", "gdp_cp_financial_institutions", "gdp_cp_insurance", "gdp_cp_real_estate", "gdp_cp_professional_sci_and_tech_services", "gdp_cp_admin_and_support_services", "gdp_cp_public_administration", "gdp_cp_education", "gdp_cp_human_health_and_social_services", "gdp_cp_other_services", "gdp_cp_basic_prices", "gdp_cp_net_taxes_on_products", "gdp_cp_market_prices"]
    fetched = fetch_parallel(ids, start, end)
    return {"headline": {"basic_prices": fetched["gdp_cp_basic_prices"], "net_taxes_on_products": fetched["gdp_cp_net_taxes_on_products"], "market_prices": fetched["gdp_cp_market_prices"]},
            "data": {i: fetched[i] for i in ids if i not in ("gdp_cp_basic_prices", "gdp_cp_net_taxes_on_products", "gdp_cp_market_prices")},
            "unit": "Naira Billions, current prices", "source": "NBS (via CBN GetAllNominalGDP)",
            "_links": hypermedia(request, "/api/v1/gdp-current-prices", indicator="gdp_cp_basic_prices", related=["gdp", "gdp_sectors", "coverage"])}


@app.get("/api/v1/gdp-real")
def get_gdp_real(request: Request, start: str | None = Query(default="2010-01-01"), end: str | None = Query(default=None)):
    """Full GDP-by-sector breakdown at constant (real) basic prices --
    supersedes the partial, stale /gdp-sectors with the live source those
    7 ids were originally one-time-seeded from."""
    ids = ["gdp_agriculture", "gdp_real_crop_production", "gdp_real_livestock", "gdp_real_forestry", "gdp_real_fishing", "gdp_industry", "gdp_real_mining_and_quarrying", "gdp_real_crude_petroleum_and_natural_gas", "gdp_real_coal_mining", "gdp_real_metal_ores", "gdp_real_quarrying_and_other_minerals", "gdp_manufacturing", "gdp_real_oil_refining", "gdp_real_cement", "gdp_real_food_beverage_and_tobacco", "gdp_real_textile_apparel_and_footwear", "gdp_real_wood_and_wood_products", "gdp_real_pulp_paper_and_paper_products", "gdp_real_chemical_and_pharmaceutical_products", "gdp_real_non_metallic_products", "gdp_real_plastic_and_rubber_products", "gdp_real_electrical_and_electronics", "gdp_real_basic_metal_iron_and_steel", "gdp_real_motor_vehicles_and_assembly", "gdp_real_other_manufacturing", "gdp_real_electricity_gas_steam_and_air_con", "gdp_real_water_supply_sewage_waste", "gdp_construction", "gdp_services", "gdp_trade", "gdp_real_accommodation_and_food_services", "gdp_real_transportation_and_storage", "gdp_real_road_transport", "gdp_real_rail_transport_and_pipelines", "gdp_real_water_transport", "gdp_real_air_transport", "gdp_real_transport_services", "gdp_real_post_and_courier_services", "gdp_real_information_and_communication", "gdp_telecommunicationsAndInformationServices", "gdp_real_publishing", "gdp_real_motion_pictures_recording_music", "gdp_real_broadcasting", "gdp_real_arts_entertainment_and_recreation", "gdp_real_finance_and_insurance", "gdp_real_financial_institutions", "gdp_real_insurance", "gdp_real_real_estate", "gdp_real_professional_sci_and_tech_services", "gdp_real_admin_and_support_services", "gdp_real_public_administration", "gdp_real_education", "gdp_real_human_health_and_social_services", "gdp_real_other_services", "gdp_real_basic_prices", "gdp_real_net_taxes_on_products", "gdp_real_market_prices"]
    fetched = fetch_parallel(ids, start, end)
    return {"headline": {"basic_prices": fetched["gdp_real_basic_prices"], "net_taxes_on_products": fetched["gdp_real_net_taxes_on_products"], "market_prices": fetched["gdp_real_market_prices"]},
            "data": {i: fetched[i] for i in ids if i not in ("gdp_real_basic_prices", "gdp_real_net_taxes_on_products", "gdp_real_market_prices")},
            "unit": "Naira Billions, constant prices", "source": "NBS (via CBN GetAllRealGDP)",
            "_links": hypermedia(request, "/api/v1/gdp-real", indicator="gdp_real_basic_prices", related=["gdp", "gdp_sectors", "gdp_current_prices", "coverage"])}


@app.get("/api/v1/cbn-balance-sheet")
def get_cbn_balance_sheet(request: Request, start: str | None = Query(default="2005-01-01"), end: str | None = Query(default=None)):
    return {"total_assets": fetch("cbn_total_assets", start, end), "total_liabilities": fetch("cbn_total_liabilities", start, end), "gold": fetch("cbn_gold", start, end), "currency_issued": fetch("cbn_currency_issued", start, end), "unit": "Naira Thousands", "source": "CBN Balance Sheet",
            "_links": hypermedia(request, "/api/v1/cbn-balance-sheet", indicator="cbn_total_assets", related=["fx_reserves", "currency_circulation", "coverage"])}


@app.get("/api/v1/analytics")
def get_analytics(request: Request):
    inf_data = fetch("inflation", "2020-01-01", None)
    fx_data = fetch("exchange_rate", "2020-01-01", None)
    # Audit #46: inflation is one value per calendar month; exchange_rate is
    # daily. Intersecting exact date strings only matched a month at all
    # when exchange_rate happened to have an observation on the 1st (not
    # always a trading day -- a few months were silently dropped), and even
    # then compared inflation's whole-month figure against a single
    # arbitrary day's rate, not anything representative of that month.
    # Average exchange_rate into one value per month first, so both sides
    # of the correlation are the same frequency and the same kind of figure.
    fx_by_month: dict[str, list[float]] = {}
    for d in fx_data:
        fx_by_month.setdefault(d["obs_date"][:7], []).append(d["value"])
    fx_monthly = {month: statistics.mean(vals) for month, vals in fx_by_month.items()}
    inf_by_month = {d["obs_date"][:7]: d["value"] for d in inf_data}
    common_months = sorted(set(inf_by_month) & set(fx_monthly))
    inf_vals = [inf_by_month[m] for m in common_months]
    fx_vals = [fx_monthly[m] for m in common_months]
    common = common_months
    # Audit #45: no overlapping dates crashed with an unhandled 500 (max()
    # on an empty list) instead of a graceful response.
    if not common:
        return {
            "pearson_correlation": None,
            "message": "No overlapping dates between inflation and exchange_rate for this period.",
            "source": "CBN, NBS",
            "_links": hypermedia(request, "/api/v1/analytics", related=["inflation", "exchange_rate", "coverage"]),
        }
    r = 0.0
    if len(common) > 1:
        mi = statistics.mean(inf_vals)
        mf = statistics.mean(fx_vals)
        num = sum((a - mi) * (b - mf) for a, b in zip(inf_vals, fx_vals, strict=False))
        den = (sum((a - mi) ** 2 for a in inf_vals) * sum((b - mf) ** 2 for b in fx_vals)) ** 0.5
        r = round(num / den, 4) if den else 0.0
    # Audit #45: this always said "strong positive" regardless of the
    # actual computed r -- the wording below is derived from r itself
    # (same strength/direction thresholds compare.html already uses:
    # |r|>0.8 strong, >0.5 moderate, else weak).
    r_abs = abs(r)
    strength = "strong" if r_abs > 0.8 else "moderate" if r_abs > 0.5 else "weak"
    direction = "positive" if r >= 0 else "negative"
    return {
        "pearson_correlation": {
            "r": r,
            "variables": ["headline_inflation", "ngn_usd_exchange_rate"],
            "period": f"{common[0]} to {common[-1]}",
            "n": len(common),
            "interpretation": f"A Pearson r of {r} indicates a {strength} {direction} association between headline inflation and the NGN/USD rate over this period. Correlation does not by itself establish causation.",
        },
        "inflation_peak": {"value": max(inf_vals), "month": common[inf_vals.index(max(inf_vals))]},
        # exchange_rate_peak.value is now the monthly average, not a single
        # day's rate (see the #46 fix above), so "month" (not "date") says
        # what it actually is.
        "exchange_rate_peak": {"value": round(max(fx_vals), 4), "month": common[fx_vals.index(max(fx_vals))], "note": "Monthly average of the daily exchange_rate series."},
        "source": "CBN, NBS",
        "_links": hypermedia(request, "/api/v1/analytics", related=["inflation", "exchange_rate", "coverage"]),
    }


@app.get("/api/v1/analytics/{indicator_id}")
def get_indicator_analytics(
    request: Request,
    indicator_id: str,
    start: str | None = Query(default="2020-01-01"),
    end: str | None = Query(default=None),
    forecast_periods: int = Query(default=3, ge=1, le=12),
):
    result = analytics_for(indicator_id, start, end, forecast_periods)
    result["_links"] = hypermedia(
        request, f"/api/v1/analytics/{indicator_id}", related=["coverage"],
        extra={"export_csv": f"/api/v1/export/{indicator_id}", "analytics_correlation": "/api/v1/analytics"},
    )
    return result


@app.get("/api/v1/forecast/{indicator_id}")
def get_forecast(
    request: Request,
    indicator_id: str,
    start: str | None = Query(default="2020-01-01"),
    end: str | None = Query(default=None),
    periods: int = Query(default=6, ge=1, le=24),
    confidence: float = Query(default=0.95, ge=0.5, le=0.99),
):
    """Holt-Winters forecast with prediction intervals. Seasonal period is
    inferred from the indicator's frequency; short series fall back to Holt's
    linear trend. Every smoothing parameter is reported (no black box)."""
    meta = require_indicator(indicator_id)
    rows = fetch(indicator_id, start, end)
    values = [float(r["value"]) for r in rows]
    if len(values) < 3:
        raise HTTPException(status_code=422, detail="Need at least 3 observations to forecast.")

    # Audit #43: same fix as analytics_for() -- step dates by the series'
    # real frequency, not always by meta["period_months"] months, and skip
    # forecasting entirely for "policy decision" series (MPR), which only
    # change at irregular MPC meeting dates with no fixed real-time cadence.
    if meta["frequency"] == "policy decision":
        raise HTTPException(status_code=422, detail="Forecasting is not meaningful for this series: MPR only "
                                                      "changes at irregular MPC meeting dates, not on a fixed "
                                                      "time interval.")
    last_date = datetime.strptime(rows[-1]["obs_date"], "%Y-%m-%d").date()
    m = forecasting.season_length_for(meta["frequency"])
    hw = _cached_holt_winters(values, m, periods, ci=confidence)
    for entry in hw["forecast"]:
        entry["obs_date"] = add_periods(last_date, meta["frequency"], entry["step"]).isoformat()

    return {
        "indicator_id": indicator_id,
        "indicator": meta["name"],
        "unit": meta["unit"],
        "frequency": meta["frequency"],
        "history_points": len(values),
        "last_observed": {"obs_date": rows[-1]["obs_date"], "value": values[-1]},
        "model": {
            "method": hw["method"], "seasonal": hw["seasonal"], "season_length": hw["season_length"],
            "params": hw["params"], "residual_std_error": hw["residual_std_error"],
        },
        "confidence": hw["confidence"],
        "forecast": hw["forecast"],
        "source": meta["source"],
        "_links": hypermedia(
            request, f"/api/v1/forecast/{indicator_id}", related=["coverage"],
            extra={"analytics": f"/api/v1/analytics/{indicator_id}",
                   "decompose": f"/api/v1/decompose/{indicator_id}",
                   "export_csv": f"/api/v1/export/{indicator_id}"},
        ),
    }


@app.get("/api/v1/decompose/{indicator_id}")
def get_decompose(
    request: Request,
    indicator_id: str,
    start: str | None = Query(default="2020-01-01"),
    end: str | None = Query(default=None),
):
    """Classical additive seasonal decomposition: value = trend + seasonal +
    residual, with a 0-1 seasonal-strength score."""
    meta = require_indicator(indicator_id)
    rows = fetch(indicator_id, start, end)
    values = [float(r["value"]) for r in rows]
    dates = [r["obs_date"] for r in rows]
    m = forecasting.season_length_for(meta["frequency"])
    decomp = forecasting.seasonal_decompose(values, m)
    return {
        "indicator_id": indicator_id,
        "indicator": meta["name"],
        "unit": meta["unit"],
        "frequency": meta["frequency"],
        "dates": dates,
        "observed": [round(v, 4) for v in values],
        **decomp,
        "source": meta["source"],
        "_links": hypermedia(
            request, f"/api/v1/decompose/{indicator_id}", related=["coverage"],
            extra={"forecast": f"/api/v1/forecast/{indicator_id}",
                   "analytics": f"/api/v1/analytics/{indicator_id}"},
        ),
    }


@app.get("/api/v1/leadlag")
def get_leadlag(
    request: Request,
    x: str = Query(..., description="Leading indicator id"),
    y: str = Query(..., description="Lagging indicator id"),
    start: str | None = Query(default="2020-01-01"),
    end: str | None = Query(default=None),
    max_lag: int = Query(default=12, ge=1, le=36),
):
    """Lead/lag cross-correlation between two indicators. A positive best lag
    means x leads y (x's past co-moves with y's present)."""
    meta_x = require_indicator(x)
    meta_y = require_indicator(y)
    xr = {r["obs_date"]: float(r["value"]) for r in fetch(x, start, end)}
    yr = {r["obs_date"]: float(r["value"]) for r in fetch(y, start, end)}
    common = sorted(set(xr) & set(yr))
    if len(common) < 4:
        raise HTTPException(status_code=422, detail="Need at least 4 overlapping observations.")
    xs = [xr[d] for d in common]
    ys = [yr[d] for d in common]
    cc = forecasting.cross_correlation(xs, ys, max_lag)
    # Audit #47: "lag" was reported as a bare count of shared-date steps,
    # with no indication of what one step of real time actually is -- the
    # same "lag=3" means three different things for two daily series, two
    # monthly series, or a daily/monthly pair. Report the real median gap
    # between the shared dates so a lag has a concrete, honest time scale,
    # plus each indicator's own curated frequency so a caller can see when
    # the two series don't share a native cadence at all.
    gap_days = sorted(
        (datetime.strptime(common[i], "%Y-%m-%d").date() - datetime.strptime(common[i - 1], "%Y-%m-%d").date()).days
        for i in range(1, len(common))
    )
    median_gap_days = gap_days[len(gap_days) // 2] if gap_days else None
    # Also flags the same "levels" risk compare.html already warns about:
    # cross-correlating raw levels can show a strong "lead" that's really
    # just two series sharing a long-run trend. Differencing first removes
    # the trend; a big gap between the two tells you how much of the
    # headline correlation is trend, not a real lead/lag relationship.
    dx = [xs[i] - xs[i - 1] for i in range(1, len(xs))]
    dy = [ys[i] - ys[i - 1] for i in range(1, len(ys))]
    cc_diff = forecasting.cross_correlation(dx, dy, max_lag) if len(dx) >= 4 else None
    return {
        "x": x, "y": y, "n": len(common),
        "period": f"{common[0]} to {common[-1]}",
        "x_frequency": meta_x["frequency"], "y_frequency": meta_y["frequency"],
        "median_gap_days": median_gap_days,
        **cc,
        "levels_vs_change": {
            "note": ("The figures above correlate raw levels, which can show a strong apparent "
                     "lead/lag that's really just both series sharing a long-run trend. "
                     "best_lag_on_first_difference uses period-over-period change instead, which "
                     "removes that shared trend -- a large gap between the two best-r values means "
                     "much of the headline relationship is trend, not a real lead/lag."),
            "best_lag_on_first_difference": cc_diff["best"] if cc_diff else None,
        },
        "interpretation": _leadlag_text(x, y, cc),
        "source": "CBN, NBS, World Bank",
        "_links": hypermedia(request, "/api/v1/leadlag", related=["analytics", "coverage"]),
    }


def _leadlag_text(x, y, cc):
    best = cc["best"]
    lag, r = best["lag"], best["r"]
    if cc["relationship"] == "x_leads_y":
        return f"{x} appears to lead {y} by {lag} period(s) (r={r}). Movements in {x} precede similar movements in {y}. This is association, not proven causation."
    if cc["relationship"] == "y_leads_x":
        return f"{y} appears to lead {x} by {abs(lag)} period(s) (r={r}). This is association, not proven causation."
    return f"{x} and {y} co-move contemporaneously (r={r}, no lead detected). Association, not proven causation."


@app.get("/api/v1/reconcile")
def list_concepts(request: Request):
    """The Reconciler's index: which concepts have more than one institution's
    figure tracked, and who tracks each one."""
    rows = supabase.table("indicators").select("concept,id,name").execute().data
    grouped: dict = {}
    for r in rows:
        if r["concept"]:
            grouped.setdefault(r["concept"], []).append({"id": r["id"], "name": r["name"]})
    return {
        "concepts": [{"concept": c, "indicators": members} for c, members in grouped.items()],
        "_links": hypermedia(request, "/api/v1/reconcile"),
    }


@app.get("/api/v1/reconcile/{concept}")
def reconcile(request: Request, concept: str):
    """The Reconciler: where two institutions report the same concept, this
    is their disagreement at every date both published a value -- never a
    winner, never an average."""
    members, rows = reconcile_concept(concept)
    frequencies = sorted({m["frequency"] for m in members if m["frequency"]})
    response = {
        "concept": concept,
        "indicators": members,
        "n": len(rows),
        "period": f"{rows[0]['obs_date']} to {rows[-1]['obs_date']}",
        "observations": rows,
        "source": ", ".join(sorted({m["source"] for m in members})),
        "_links": hypermedia(request, f"/api/v1/reconcile/{concept}", related=["reconcile_index"]),
    }
    # Audit #126: members can share an obs_date by coincidence of date
    # convention (e.g. a quarterly NBS figure stored at YYYY-01-01 lands
    # on the same date as an annual World Bank/IMF figure) without
    # describing the same real-world period at all -- confirmed live for
    # gdp_growth_rate (NBS quarterly vs IMF/World Bank annual) and
    # inflation_rate (NBS monthly vs IMF/World Bank annual). A caller
    # comparing "disagreement" here without knowing this would be
    # comparing a quarter's growth to a full year's. Flag it rather than
    # let it look like a same-period discrepancy.
    if len(frequencies) > 1:
        response["frequency_mismatch_warning"] = (
            f"These indicators do not all report at the same frequency ({', '.join(frequencies)}). "
            "A shared obs_date does not mean they describe the same real-world period -- e.g. a "
            "quarterly figure stored on a year's first day can land on the same date as an annual "
            "figure for that year. Compare with care."
        )
    return response


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)


def _ask_enabled() -> bool:
    # Audit #136: the configured Anthropic key was out of credits, so every
    # call hung ~37s then 502'd for anonymous callers -- a broken feature,
    # not a working one. Audit #138/#139: even funded, the endpoint had no
    # auth and no concurrency cap, so a funded key is itself a cost/DoS
    # exposure armed by nothing but an empty wallet. Decision: keep /ask
    # offline until both are true -- the key is funded *and* real auth
    # (not just the best-effort NPE_API_KEYS/IP rate-limit below) is in
    # front of it. Flip this on deliberately when that's done; don't let a
    # key alone silently re-enable a feature that was pulled for safety.
    return os.environ.get("NPE_ASK_ENABLED", "false").strip().lower() in ("1", "true", "yes")


@app.post("/api/v1/ask")
def ask_the_data(request: Request, body: AskRequest):
    """Natural-language questions answered strictly from real platform figures.
    Retrieves the relevant indicators, hands the figures to the model, and
    instructs it to answer only from them and cite each one. Returns 503 if
    disabled (see _ask_enabled) or if no ANTHROPIC_API_KEY is configured, so
    the rest of the API is unaffected."""
    if not _ask_enabled():
        raise HTTPException(
            status_code=503,
            detail="The AI assistant is temporarily disabled (audit #136-139: "
                   "pending a funded key and real authentication in front of it). "
                   "Every other endpoint is unaffected.",
        )
    if not ai_assistant.key_configured():
        raise HTTPException(status_code=503, detail="AI assistant not configured (set ANTHROPIC_API_KEY).")

    # Same question asked twice within the cache window gets the same
    # answer without a second paid Anthropic call -- the underlying data
    # context is itself only refreshed on this same TTL (see fetch()'s
    # _cache_get/_cache_put), so there's nothing more current to buy by
    # re-asking. Normalized (casefold + collapsed whitespace) so trivial
    # variations ("Inflation?" vs "inflation ?") still hit.
    cache_key = ("ask", " ".join(body.question.casefold().split()))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    ids = ai_assistant.match_indicators(body.question, INDICATORS)
    if not ids:
        # Fallback context when nothing matched. Must be real indicator IDs
        # (audit #133: "gdp"/"interest_rate" are not keys in INDICATORS --
        # they're "gdp_growth"/"mpr" -- so the old list silently gave the
        # model no GDP or policy-rate context for unmatched questions).
        ids = [i for i in ("inflation", "exchange_rate", "gdp_growth", "fx_reserves", "mpr")
               if i in INDICATORS]

    context = {"available_indicator_count": len(INDICATORS), "indicators": {}}
    for iid in ids:
        a = analytics_for(iid, "2020-01-01", None, 3)
        if a.get("data_points"):
            context["indicators"][iid] = {
                "name": a.get("indicator"), "unit": a.get("unit"),
                "latest": a.get("latest"),
                "previous_change": a.get("previous_change"),
                "year_over_year_change": a.get("year_over_year_change"),
                "trend": a.get("trend"),
                "forecast_next": (a.get("forecast") or [None])[0],
            }

    try:
        result = ai_assistant.call_anthropic(
            ai_assistant.build_user_message(body.question, context),
            api_key=os.environ["ANTHROPIC_API_KEY"],
        )
    except Exception as exc:  # network / API error
        # Never surface the upstream provider's error text to callers (audit
        # #137: it leaked the Anthropic billing state -- "credit balance too
        # low" -- to anonymous callers). Log server-side, return generic.
        logger.warning("AI request to Anthropic failed: %s", exc)
        raise HTTPException(status_code=502, detail="AI request failed upstream. Please retry shortly.") from exc

    response = {
        "question": body.question,
        "answer": result["text"],
        "model": result.get("model"),
        "data_used": context,
        "disclaimer": "Generated from the figures shown in data_used. Correlation is not causation. Not financial advice.",
        "_links": hypermedia(request, "/api/v1/ask", related=["analytics", "coverage"]),
    }
    _cache_put(cache_key, response)
    return response


@app.get("/api/v1/coverage")
def get_coverage(request: Request, start: str | None = Query(default=None), end: str | None = Query(default=None)):
    # Audit #49: a 2020-01-01 default undercounted total_observations by
    # roughly 3x against the live database (confirmed: this endpoint
    # reported ~122,500 when the real total across all history is
    # 356,000+), since many indicators' real history starts well before
    # 2020 (CBN financials to 1960, GDP sectors to 1981, etc.). A coverage
    # endpoint's whole purpose is reporting how much data actually exists,
    # so it must default to the full history, not an arbitrary window.
    start = _resolve_start(start)
    end = _resolve_end(end)  # echoed in the response below -- must be the resolved date, not None
    indicators = []
    total_observations = 0
    sources = set()

    stale_count = 0
    for indicator_id, meta in INDICATORS.items():
        rows = fetch(indicator_id, start, end)
        values = [float(row["value"]) for row in rows]
        dates = [row["obs_date"] for row in rows]
        row_sources = sorted({row["source"] for row in rows if row.get("source")})
        sources.update(row_sources)
        total_observations += len(rows)
        # Audit #31/#129: a per-indicator freshness check against this
        # indicator's own declared cadence, not a flat day count applied to
        # every series regardless of whether it updates daily or annually.
        fresh = validation.staleness(dates[-1] if dates else None, meta["frequency"])
        if fresh["stale"]:
            stale_count += 1
        indicators.append({
            "indicator_id": indicator_id,
            "name": meta["name"],
            "frequency": meta["frequency"],
            "unit": meta["unit"],
            "source": meta["source"],
            "observations": len(rows),
            "first_date": dates[0] if dates else None,
            "last_date": dates[-1] if dates else None,
            "minimum": round(min(values), 4) if values else None,
            "maximum": round(max(values), 4) if values else None,
            "database_sources": row_sources,
            "stale": fresh["stale"],
            "days_since_last": fresh["days_since_last"],
        })

    return {
        "start": start,
        "end": end,
        "total_observations": total_observations,
        "indicator_count": len(indicators),
        "stale_count": stale_count,
        "source_count": len(sources),
        "sources": sorted(sources),
        "indicators": indicators,
        "_links": hypermedia(request, "/api/v1/coverage", related=list(API_LINKS)),
    }


@app.get("/api/v1/export/{indicator_id}")
def export_indicator_csv(request: Request, indicator_id: str, start: str | None = Query(default=None), end: str | None = Query(default=None)):
    require_indicator(indicator_id)
    start = _resolve_start(start)
    rows = fetch(indicator_id, start, end)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["indicator_id", "obs_date", "value", "source"])
    writer.writeheader()
    for row in rows:
        writer.writerow({"indicator_id": indicator_id, "obs_date": row["obs_date"], "value": row["value"], "source": row.get("source", "")})

    # A CSV body carries no JSON `_links`; hypermedia for non-JSON representations
    # goes in the RFC 8288 Link header instead, keeping the API Level 3 end to end.
    base = _base_url(request)
    link_header = (
        f'<{base}/api/v1/export/{indicator_id}>; rel="self", '
        f'<{base}/api/v1/analytics/{indicator_id}>; rel="analytics", '
        f'<{base}/>; rel="index"'
    )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{indicator_id}_{start}_{end}.csv"',
            "Link": link_header,
        },
    )


@app.post("/api/v1/observations")
def append_observation(request: Request, payload: ObservationIn, commit: bool = Query(default=False), strict: bool = Query(default=False)):
    # Audit #31: this was the one write path that skipped the plausibility
    # layer entirely (range/jump/scale checks) -- validate_csv/ingest_csv
    # already ran it. `strict` mirrors ingest_csv's own flag: by default a
    # warning is written but flagged, never silently dropped or silently
    # rejected; strict=True promotes warnings to hard rejections.
    meta = require_indicator(payload.indicator_id)
    recent = [h["value"] for h in fetch(payload.indicator_id)[-12:]]
    issues = validation.check_observation(
        payload.indicator_id, payload.obs_date, payload.value,
        unit=meta.get("unit"), recent=recent, strict=strict,
    )
    errors = [i["message"] for i in issues if i["severity"] == "error"]
    warnings = [i["message"] for i in issues if i["severity"] == "warn"]
    if errors:
        raise HTTPException(status_code=422, detail={
            "message": "Observation rejected by the validation layer (audit #31); nothing was written.",
            "reasons": errors,
        })

    stored = store_observation(payload, commit=commit)
    if warnings:
        stored = {**stored, "warnings": warnings}
    return {"message": "Observation normalized successfully.", "write_enabled": WRITES_ACTUALLY_ENABLED, "observation": stored,
            "_links": hypermedia(request, "/api/v1/observations", indicator=payload.indicator_id, related=["coverage"])}


@app.post("/api/v1/validate/csv")
async def validate_csv(
    request: Request,
    indicator_id: str = Form(...),
    strict: bool = Form(default=False),
    file: UploadFile = File(...),
):
    """The platform's Validation Layer exposed as a service: returns a
    per-row verdict report for any uploaded CSV and NEVER writes. Beyond
    format/finiteness/future-date/duplicate checks, it runs the plausibility
    layer (audit #31): unit-aware range, 1000x unit/scale anomalies, and large
    jumps versus the series so far. Rows with an error are "rejected"; rows
    that are writable but suspicious are "valid" with a non-empty `warnings`
    list. strict=true promotes warnings to rejections."""
    require_indicator(indicator_id)
    unit = INDICATORS.get(indicator_id, {}).get("unit")
    content = await file.read()
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "obs_date" not in reader.fieldnames or "value" not in reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV must contain obs_date and value columns.")

    rows, seen_dates, recent, valid_count, flagged_count = [], set(), [], 0, 0
    for row_number, row in enumerate(reader, start=2):
        raw_date = (row.get("obs_date") or "").strip()
        raw_value = str(row.get("value") or "").strip().replace(",", "")
        errors, warnings = [], []
        obs_date = value = None
        try:
            obs_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
        except ValueError:
            errors.append("obs_date must be an ISO date (YYYY-MM-DD)")
        try:
            value = float(raw_value)
            if not math.isfinite(value):
                value = None
                errors.append("value must be a finite number (NaN/Infinity rejected)")
        except ValueError:
            errors.append("value must be numeric")
        if obs_date and obs_date.isoformat() in seen_dates:
            errors.append("duplicate obs_date within this file")
        if obs_date:
            seen_dates.add(obs_date.isoformat())

        # Plausibility layer — only when we have a usable value+date.
        if value is not None and obs_date is not None:
            for issue in validation.check_observation(
                indicator_id, obs_date, value, unit=unit, recent=recent, strict=strict,
            ):
                (errors if issue["severity"] == "error" else warnings).append(issue["message"])

        if errors:
            rows.append({"row": row_number, "status": "rejected", "reasons": errors,
                         "warnings": warnings,
                         "input": {"obs_date": raw_date, "value": raw_value}})
        else:
            valid_count += 1
            if warnings:
                flagged_count += 1
            recent.append(value)
            rows.append({"row": row_number, "status": "valid", "warnings": warnings,
                         "normalized": {"indicator_id": indicator_id, "obs_date": obs_date.isoformat(),
                                        "value": round(value, 4)}})

    return {
        "indicator_id": indicator_id,
        "unit": unit,
        "strict": strict,
        "rows_total": len(rows),
        "rows_valid": valid_count,
        "rows_flagged": flagged_count,
        "rows_rejected": len(rows) - valid_count,
        "written_to_database": False,
        "note": "Validation report only — this endpoint never writes to the live database.",
        "rows": rows,
        "_links": hypermedia(request, "/api/v1/validate/csv", indicator=indicator_id, related=["coverage"]),
    }


@app.post("/api/v1/ingest/csv")
async def ingest_csv(
    request: Request,
    indicator_id: str = Form(...),
    source: str = Form(default="UPLOAD"),
    commit: bool = Form(default=False),
    strict: bool = Form(default=False),
    file: UploadFile = File(...),
):
    """Ingest a CSV, running the full validation layer (audit #31) first. The
    whole file is validated before anything is written: if any row has an
    error (bad format, future date, in-file duplicate, or -- in strict mode --
    a plausibility warning), the upload is rejected with a per-row reason list
    and nothing is written. Otherwise the rows are written, with any
    plausibility warnings reported alongside. Error messages never echo the
    raw row back (audit #33)."""
    require_indicator(indicator_id)
    unit = INDICATORS.get(indicator_id, {}).get("unit")
    content = await file.read()
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "obs_date" not in reader.fieldnames or "value" not in reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV must contain obs_date and value columns.")

    good, bad, seen_dates, recent, warned = [], [], set(), [], 0
    for row_number, row in enumerate(reader, start=2):
        raw_date = (row.get("obs_date") or "").strip()
        raw_value = str(row.get("value") or "").strip().replace(",", "")
        errors, warnings = [], []
        obs_date = value = None
        try:
            obs_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
        except ValueError:
            errors.append("obs_date must be an ISO date (YYYY-MM-DD)")
        try:
            value = float(raw_value)
            if not math.isfinite(value):
                value = None
                errors.append("value must be finite")
        except ValueError:
            errors.append("value must be numeric")
        if obs_date and obs_date.isoformat() in seen_dates:
            errors.append("duplicate obs_date within this file")
        if obs_date:
            seen_dates.add(obs_date.isoformat())
        if value is not None and obs_date is not None:
            for issue in validation.check_observation(
                indicator_id, obs_date, value, unit=unit, recent=recent, strict=strict,
            ):
                (errors if issue["severity"] == "error" else warnings).append(issue["message"])
        if errors:
            bad.append({"row": row_number, "reasons": errors})  # never echo the raw row (#33)
        else:
            recent.append(value)
            if warnings:
                warned += 1
            good.append((obs_date, value, (row.get("source") or source).strip()[:20], warnings))

    if bad:
        raise HTTPException(status_code=422, detail={
            "message": "Upload rejected by the validation layer; nothing was written.",
            "rows_rejected": len(bad), "problems": bad[:200],
            "hint": "Fix the rows above, or call /api/v1/validate/csv for the full report. "
                    "Use strict=false to allow plausibility-warned rows.",
        })

    stored = []
    for obs_date, value, src, warnings in good:
        result = store_observation(
            ObservationIn(indicator_id=indicator_id, obs_date=obs_date, value=value, source=src),
            commit=commit,
        )
        if warnings:
            result = {**result, "warnings": warnings}
        stored.append(result)

    return {
        "message": "CSV validated and normalized successfully.",
        "write_enabled": WRITES_ACTUALLY_ENABLED,
        "indicator_id": indicator_id,
        "rows_processed": len(stored),
        "rows_flagged": warned,
        "rows_committed": sum(1 for row in stored if row.get("committed")),
        "rows": stored,
        "_links": hypermedia(request, "/api/v1/ingest/csv", indicator=indicator_id, related=["coverage"]),
    }
