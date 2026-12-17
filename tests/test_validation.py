"""Tests for the data validation layer (audit #31)."""

import datetime as _dt

import validation


def codes(issues):
    return {i["code"] for i in issues}


def sev(issues, code):
    return next(i["severity"] for i in issues if i["code"] == code)


# ── single-observation checks ────────────────────────────────────────

def test_clean_value_has_no_issues():
    assert validation.check_observation("inflation", "2026-01-01", 14.0,
                                        unit="Percent (%)", recent=[20, 18, 16, 15]) == []


def test_1000x_unit_error_is_flagged_as_scale_anomaly():
    # convertible currencies sit ~2.6e10; a value 1000x smaller is a unit error
    issues = validation.check_observation(
        "cbn_convertible_currencies", "2026-11-01", 2.6e7,
        unit="Naira Thousands", recent=[2.60e10, 2.61e10, 2.62e10, 2.63e10])
    assert "scale_anomaly" in codes(issues)
    assert sev(issues, "scale_anomaly") == "warn"


def test_order_of_magnitude_typo_is_flagged_as_jump():
    issues = validation.check_observation("mpr", "2026-01-01", 275.0,
                                          unit="Percent (%)", recent=[27.0, 27.0, 27.5, 27.5])
    assert "large_jump" in codes(issues)


def test_small_in_range_error_is_not_detectable():
    # Honest limitation: 26.75 vs a true 27.5 can't be caught without a 2nd source
    assert validation.check_observation("mpr", "2026-01-01", 26.75,
                                        unit="Percent (%)", recent=[27.0, 27.0, 27.5, 27.5]) == []


def test_out_of_range_percent_flagged():
    issues = validation.check_observation("inflation", "2026-01-01", 5000.0,
                                          unit="Percent (%)", recent=[20, 21, 22, 23])
    assert "above_range" in codes(issues)


def test_zero_and_negative_fx_rate_flagged():
    assert "zero_sentinel" in codes(
        validation.check_observation("exchange_rate", "2026-01-01", 0.0, unit="Naira per USD",
                                     recent=[1500, 1510, 1520, 1530]))
    assert "below_range" in codes(
        validation.check_observation("exchange_rate", "2026-01-01", -5.0, unit="Naira per USD",
                                     recent=[1500, 1510, 1520, 1530]))


def test_future_date_is_an_error():
    issues = validation.check_observation("inflation", "2099-01-01", 20.0, unit="Percent (%)")
    assert "date_future" in codes(issues)
    assert sev(issues, "date_future") == "error"


def test_nonfinite_is_an_error():
    assert "value_not_finite" in codes(
        validation.check_observation("inflation", "2026-01-01", float("inf"), unit="Percent (%)"))


def test_legit_fx_reform_move_is_not_flagged():
    # ~95% move is below the jump threshold -- real data must not be blocked
    assert validation.check_observation("exchange_rate", "2023-07-01", 900.0, unit="Naira per USD",
                                        recent=[461, 460, 462, 461]) == []


def test_strict_promotes_warnings_to_errors():
    issues = validation.check_observation("inflation", "2026-01-01", 5000.0,
                                          unit="Percent (%)", recent=[20, 21, 22, 23], strict=True)
    assert all(i["severity"] == "error" for i in issues)


# ── batch ─────────────────────────────────────────────────────────────

def test_validate_batch_splits_accepted_flagged_rejected():
    rows = [
        {"indicator_id": "mpr", "obs_date": "2025-01-01", "value": 27.0, "source": "CBN"},
        {"indicator_id": "mpr", "obs_date": "2025-02-01", "value": 27.5, "source": "CBN"},
        {"indicator_id": "mpr", "obs_date": "2025-03-01", "value": 27.5, "source": "CBN"},
        {"indicator_id": "mpr", "obs_date": "2025-04-01", "value": 2750.0, "source": "CBN"},  # typo
        {"indicator_id": "mpr", "obs_date": "2099-01-01", "value": 27.0, "source": "CBN"},    # future
    ]
    accepted, flagged, rejected, report = validation.validate_batch(rows, units={"mpr": "Percent (%)"})
    assert report["accepted"] == 3
    assert report["flagged"] == 1 and flagged[0]["value"] == 2750.0
    assert report["rejected"] == 1 and rejected[0]["value"] == 27.0  # the future-dated one


def test_second_source_cross_check():
    assert validation.check_against_source(27.0, 27.0) is None
    assert validation.check_against_source(27.0, 20.1) is not None  # beyond 2% tolerance


# ── range helper ──────────────────────────────────────────────────────

def test_range_for_unit():
    assert validation.range_for_unit("Percent (%)") == (-100.0, 1000.0)
    assert validation.range_for_unit("Naira per USD")[0] == 0.0
    assert validation.range_for_unit("Naira Thousands") is None  # amounts unbounded (scale check guards)


# ── frequency-aware staleness ────────────────────────────────────────

def test_staleness_uses_the_indicators_own_cadence_not_a_flat_threshold():
    """A daily series going dark for 10 days is stale; a quarterly series
    with the exact same real-world gap (10 days since its last point) is
    not -- the grace period must come from the indicator's own declared
    frequency, never one flat day count applied to every series."""
    today = _dt.date(2025, 6, 15)
    last = _dt.date(2025, 6, 5)  # 10 days ago for both
    daily = validation.staleness(last, "daily", today=today)
    quarterly = validation.staleness(last, "quarterly", today=today)
    assert daily["stale"] is True
    assert quarterly["stale"] is False
    assert daily["days_since_last"] == quarterly["days_since_last"] == 10


def test_staleness_accepts_iso_string_dates():
    today = _dt.date(2025, 6, 15)
    result = validation.staleness("2025-06-05", "daily", today=today)
    assert result["stale"] is True
    assert result["days_since_last"] == 10


def test_staleness_no_data_at_all_is_always_stale():
    result = validation.staleness(None, "monthly")
    assert result["stale"] is True
    assert result["days_since_last"] is None


def test_staleness_unknown_frequency_is_unknown_not_fresh():
    """An indicator with no recognized cadence must not be silently
    reported as fresh -- unknown stays unknown (None), distinct from
    both True and False."""
    result = validation.staleness(_dt.date(2020, 1, 1), "some new cadence", today=_dt.date(2025, 1, 1))
    assert result["stale"] is None
    assert result["grace_days"] is None


# ── cross-series ordering (audit #116/#117) ──────────────────────────

def _rows(*triples):
    """triples of (indicator_id, obs_date, value) -> observation dicts."""
    return [{"indicator_id": iid, "obs_date": d, "value": v} for iid, d, v in triples]


def test_ordering_triplet_flags_a_violating_date():
    rows = _rows(
        ("nfem_lowest", "2025-01-16", 1500.0),
        ("nfem_closing", "2025-01-16", 1513.0),  # above highest -- violates close <= high
        ("nfem_highest", "2025-01-16", 1510.0),
    )
    violations = validation.check_ordering_triplet(
        rows, low_id="nfem_lowest", mid_id="nfem_closing", high_id="nfem_highest",
    )
    assert len(violations) == 1
    assert violations[0]["obs_date"] == "2025-01-16"
    assert violations[0]["nfem_closing"] == 1513.0


def test_ordering_triplet_accepts_a_valid_date():
    rows = _rows(
        ("nfem_lowest", "2025-02-11", 1500.0),
        ("nfem_closing", "2025-02-11", 1505.0),
        ("nfem_highest", "2025-02-11", 1510.0),
    )
    assert validation.check_ordering_triplet(
        rows, low_id="nfem_lowest", mid_id="nfem_closing", high_id="nfem_highest",
    ) == []


def test_ordering_triplet_skips_incomplete_dates_without_crashing():
    # Only two of the three legs present for this date -- nothing to compare.
    rows = _rows(
        ("nfem_lowest", "2025-03-01", 1500.0),
        ("nfem_closing", "2025-03-01", 1600.0),
    )
    assert validation.check_ordering_triplet(
        rows, low_id="nfem_lowest", mid_id="nfem_closing", high_id="nfem_highest",
    ) == []


def test_ordering_triplet_ignores_unrelated_indicator_ids_in_the_same_batch():
    rows = _rows(
        ("nfem_lowest", "2025-04-01", 1500.0),
        ("nfem_closing", "2025-04-01", 1505.0),
        ("nfem_highest", "2025-04-01", 1510.0),
        ("mpr", "2025-04-01", 27.0),
    )
    assert validation.check_ordering_triplet(
        rows, low_id="nfem_lowest", mid_id="nfem_closing", high_id="nfem_highest",
    ) == []
