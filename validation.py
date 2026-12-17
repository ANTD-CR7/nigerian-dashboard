"""Data validation layer (audit finding #31).

The platform's ingestion only ever checked format, finiteness, future dates
and in-file duplicates. It never checked whether a value was *plausible* --
which is how unit errors (values 1000x off), typos and out-of-range figures
reached the live data. This module adds that layer as pure functions (no I/O):
a caller passes an observation plus, optionally, the indicator's unit and its
recent prior values, and gets back a list of issues.

Two severities:
  * "error" -- unambiguously invalid; the row should be rejected.
  * "warn"  -- suspicious; the row should be WRITTEN but flagged for review,
               never silently accepted. (Rejecting on suspicion would lose
               legitimate data -- e.g. the real 2023 FX-reform jumps.)

Pass strict=True to promote every "warn" to "error" (e.g. for an interactive
upload where a human is present to fix the file).

Deliberate limitation: a small, in-range value error with no second source --
e.g. an MPR stored as 26.75 when the CBN set 27.00 -- is NOT detectable here.
Catching that needs a second-source cross-check (see check_against_source),
which only helps where another series reports the same concept.
"""

from __future__ import annotations

import datetime as _dt
import math
import statistics

# Thresholds. Tuned to catch gross errors (unit/scale, typos, impossibilities)
# without flagging ordinary economic moves. All overridable per call.
SCALE_RATIO = 100.0        # |value / recent-median| beyond this ~= a unit/scale error (1000x -> 1000)
JUMP_FRAC = 1.5            # |value - previous| / |previous| beyond this = a large jump to review
MIN_RECENT_FOR_STATS = 3  # need at least this many priors before scale/jump checks fire
MIN_PLAUSIBLE_DATE = _dt.date(1900, 1, 1)

# How many days late a series' last observation can be, past its own
# declared cadence, before it counts as stale. Not a single flat threshold
# for every indicator (daily FX/oil data going a week dark is a real
# problem; a quarterly GDP series doing the same is normal reporting lag) --
# keyed by the same `frequency` string already curated in INDICATORS.
# "policy decision" (MPC) meets roughly every 6-8 weeks but on no fixed
# calendar, so its grace period is deliberately the loosest of the regular
# cadences, short of being unbounded.
STALE_GRACE_DAYS = {
    "daily": 5,
    "monthly": 45,
    "quarterly": 120,
    "annual": 420,
    "policy decision": 100,
}


def staleness(last_date, frequency: str | None, *, today=None):
    """Is this indicator's latest observation overdue for its own cadence?

    `last_date`: the series' latest obs_date (date or ISO string), or None
    if the series has no data at all. `frequency`: the indicator's curated
    frequency string (e.g. "daily", "quarterly") -- an unrecognized or
    missing frequency means "unknown cadence", never silently "not stale".

    Returns {"stale": bool, "days_since_last": int | None, "grace_days": int | None}.
    """
    if last_date is None:
        return {"stale": True, "days_since_last": None, "grace_days": None}
    if isinstance(last_date, str):
        last_date = _dt.date.fromisoformat(last_date)
    today = today or _dt.date.today()
    days_since = (today - last_date).days
    grace = STALE_GRACE_DAYS.get((frequency or "").lower())
    if grace is None:
        return {"stale": None, "days_since_last": days_since, "grace_days": None}
    return {"stale": days_since > grace, "days_since_last": days_since, "grace_days": grace}


# Per-unit single-observation plausible range, keyed by a coarse "kind" derived
# from the unit label so it covers every indicator without a per-id table.
# (lo, hi); None = unbounded that side. Breaching this is a "warn", not an
# "error" -- the bounds are intentionally generous, so a breach means "very
# likely wrong, look", not "definitely invalid".
_RANGE_BY_KIND = {
    "percent":     (-100.0, 1000.0),   # inflation can be negative; rates rarely above ~100
    "naira_rate":  (0.0, 100000.0),    # NGN per unit of FX; >0, and ₦100k/unit is absurd
    "usd":         (0.0, None),
    "barrel":      (0.0, None),
    "index":       (0.0, None),
    "count":       (0.0, None),
    # naira amounts (thousands/millions/plain) are intentionally unbounded:
    # flows can be negative and stocks span many orders of magnitude. The
    # scale check below is what guards these.
}


def _unit_kind(unit: str | None) -> str | None:
    if not unit:
        return None
    u = unit.lower()
    if "percent" in u or "%" in u:
        return "percent"
    if "per usd" in u or "per gbp" in u or "per eur" in u or "naira per" in u or "ngn per" in u:
        return "naira_rate"
    if "barrel" in u:
        return "barrel"
    if "index" in u:
        return "index"
    if "count" in u:
        return "count"
    if u in ("usd", "us dollars") or "usd billion" in u or "usd million" in u:
        return "usd"
    if "naira" in u or "ngn" in u:
        return "naira_amount"
    return None


def range_for_unit(unit: str | None):
    """Plausible (lo, hi) for a single value given its unit, or None if the
    unit implies no hard bound (e.g. a Naira stock/flow)."""
    return _RANGE_BY_KIND.get(_unit_kind(unit))


def _issue(severity, code, message):
    return {"severity": severity, "code": code, "message": message}


def check_observation(
    indicator_id: str,
    obs_date,
    value,
    *,
    unit: str | None = None,
    recent: list | None = None,
    strict: bool = False,
    scale_ratio: float = SCALE_RATIO,
    jump_frac: float = JUMP_FRAC,
):
    """Return a list of issues for one observation.

    recent: prior values for THIS indicator in chronological order (oldest
    first), used for the scale and jump checks. Pass the series so far, the
    DB history, or nothing. value/recent are numbers; obs_date is a date or an
    ISO string.
    """
    issues = []

    # ── value: finite number ─────────────────────────────────────────
    try:
        v = float(value)
    except (TypeError, ValueError):
        issues.append(_issue("error", "value_not_numeric", "value is not a number"))
        return _finalize(issues, strict)
    if not math.isfinite(v):
        issues.append(_issue("error", "value_not_finite", "value is NaN or Infinity"))
        return _finalize(issues, strict)

    # ── date: parseable and in a sane window ─────────────────────────
    d = obs_date
    if isinstance(d, str):
        try:
            d = _dt.date.fromisoformat(d.strip())
        except (ValueError, TypeError):
            issues.append(_issue("error", "date_invalid", "obs_date is not an ISO date (YYYY-MM-DD)"))
            d = None
    if isinstance(d, _dt.date):
        if d > _dt.date.today():
            issues.append(_issue("error", "date_future", f"obs_date {d.isoformat()} is in the future"))
        elif d < MIN_PLAUSIBLE_DATE:
            issues.append(_issue("error", "date_too_old", f"obs_date {d.isoformat()} is before {MIN_PLAUSIBLE_DATE.isoformat()}"))

    # ── unit-aware range ─────────────────────────────────────────────
    rng = range_for_unit(unit)
    if rng is not None:
        lo, hi = rng
        if lo is not None and v < lo:
            issues.append(_issue("warn", "below_range", f"value {v:g} is below the plausible minimum {lo:g} for unit '{unit}'"))
        if hi is not None and v > hi:
            issues.append(_issue("warn", "above_range", f"value {v:g} is above the plausible maximum {hi:g} for unit '{unit}'"))
    # A zero rate/price is almost always a missing-data sentinel, not a real 0.
    if _unit_kind(unit) in ("naira_rate", "usd", "barrel") and v == 0:
        issues.append(_issue("warn", "zero_sentinel", "value is exactly 0 for a rate/price (often a missing-data placeholder)"))

    # ── scale & jump vs recent history ───────────────────────────────
    clean_recent = [float(x) for x in (recent or []) if x is not None and math.isfinite(float(x))]
    if len(clean_recent) >= MIN_RECENT_FOR_STATS:
        nz = [abs(x) for x in clean_recent if x != 0]
        if nz and v != 0:
            median = statistics.median(nz)
            if median > 0:
                ratio = max(abs(v) / median, median / abs(v))
                if ratio >= scale_ratio:
                    issues.append(_issue(
                        "warn", "scale_anomaly",
                        f"value {v:g} is {ratio:.0f}x off this series' recent median ({median:g}) "
                        f"-- likely a unit/scale error"))
        prev = clean_recent[-1]
        if prev != 0:
            change = abs(v - prev) / abs(prev)
            if change > jump_frac:
                issues.append(_issue(
                    "warn", "large_jump",
                    f"value {v:g} is a {change*100:.0f}% change from the previous value ({prev:g})"))

    return _finalize(issues, strict)


def _finalize(issues, strict):
    if strict:
        for i in issues:
            if i["severity"] == "warn":
                i["severity"] = "error"
    return issues


def check_against_source(value, other_source_value, *, tol_abs=None, tol_frac=0.02):
    """Optional second-source cross-check (audit #126/#135 territory). Given
    the same concept reported by another institution at the same date, flag a
    disagreement beyond tolerance. Returns an issue or None. This is the only
    check that can catch a small, in-range value error -- but only where a
    second source exists."""
    try:
        a, b = float(value), float(other_source_value)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    diff = abs(a - b)
    if tol_abs is not None and diff <= tol_abs:
        return None
    if b != 0 and diff / abs(b) <= tol_frac:
        return None
    if b == 0 and diff == 0:
        return None
    return _issue("warn", "source_disagreement",
                  f"value {a:g} disagrees with the other source's {b:g} "
                  f"(diff {diff:g}) beyond tolerance")


def check_ordering_triplet(rows, *, low_id, mid_id, high_id):
    """Cross-series ordering check (audit #116/#117): three sibling
    indicator_ids reported for the same obs_date (e.g. nfem_lowest/
    nfem_closing/nfem_highest, or a currency's buying/central/selling) are
    expected to satisfy low <= mid <= high on every date. `validate_batch`
    can't catch this -- it checks one indicator_id's own history, never a
    same-date relationship across different ids.

    This never rejects or alters a row: with three legs, an ordering
    violation doesn't say which leg is wrong without checking the primary
    source for that specific date (CLAUDE.md hard rule #2 -- never correct
    an economic figure from memory). It only flags the date for review.

    `rows`: observation dicts that may include any of the three ids, mixed
    with unrelated ids (as a connector's full batch would be) -- non-matching
    rows are ignored. Returns a list of {"obs_date", low_id, mid_id, high_id}
    dicts, one per violating date where all three legs are present.
    """
    by_date: dict = {}
    for r in rows:
        iid = str(r.get("indicator_id", ""))
        if iid in (low_id, mid_id, high_id):
            by_date.setdefault(str(r.get("obs_date", "")), {})[iid] = r.get("value")

    violations = []
    for obs_date, legs in sorted(by_date.items()):
        if low_id not in legs or mid_id not in legs or high_id not in legs:
            continue  # incomplete triplet for this date -- nothing to compare
        try:
            lo, mid, hi = float(legs[low_id]), float(legs[mid_id]), float(legs[high_id])
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(lo) and math.isfinite(mid) and math.isfinite(hi)):
            continue
        if not (lo <= mid <= hi):
            violations.append({
                "obs_date": obs_date, low_id: lo, mid_id: mid, high_id: hi,
            })
    return violations


def validate_batch(rows, *, units=None, strict=False):
    """Validate a batch of observation dicts {indicator_id, obs_date, value,
    source}. Groups by indicator and feeds each indicator's own earlier values
    (sorted by date) as `recent`, so a single bad row among good history is
    caught without any external lookup. `units`: optional {indicator_id: unit}.

    Returns (accepted, flagged, rejected, report) where accepted+flagged are
    the rows safe to write (flagged carry warnings for review) and rejected
    carry errors. report is a compact summary.
    """
    units = units or {}
    by_ind: dict = {}
    for r in rows:
        by_ind.setdefault(str(r.get("indicator_id", "")), []).append(r)

    accepted, flagged, rejected = [], [], []
    for iid, group in by_ind.items():
        ordered = sorted(group, key=lambda r: str(r.get("obs_date", "")))
        history: list = []
        for r in ordered:
            issues = check_observation(
                iid, r.get("obs_date"), r.get("value"),
                unit=units.get(iid), recent=history, strict=strict,
            )
            errors = [i for i in issues if i["severity"] == "error"]
            warns = [i for i in issues if i["severity"] == "warn"]
            if errors:
                rejected.append({**r, "issues": issues})
            elif warns:
                flagged.append({**r, "issues": warns})
                history.append(r.get("value"))
            else:
                accepted.append(r)
                history.append(r.get("value"))

    report = {
        "rows_in": len(rows),
        "accepted": len(accepted),
        "flagged": len(flagged),
        "rejected": len(rejected),
        "flagged_detail": [
            {"indicator_id": r.get("indicator_id"), "obs_date": r.get("obs_date"),
             "value": r.get("value"), "issues": [i["code"] for i in r["issues"]]}
            for r in flagged[:200]
        ],
        "rejected_detail": [
            {"indicator_id": r.get("indicator_id"), "obs_date": r.get("obs_date"),
             "value": r.get("value"), "issues": [i["code"] for i in r["issues"]]}
            for r in rejected[:200]
        ],
    }
    return accepted, flagged, rejected, report
