"""
Unit tests for the pure validation/analytics logic in the root main.py
API. Network calls to Supabase are monkeypatched out so these run
offline and fast -- they check the math and validation rules, not
connectivity.
"""

import asyncio
import io as _io
import math
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ai_assistant
import forecasting
import main
from collectors.world_bank import WorldBankConnector


def test_add_months_handles_year_rollover():
    assert main.add_months(date(2024, 11, 1), 3) == date(2025, 2, 1)


def test_add_months_clamps_day_to_28():
    assert main.add_months(date(2024, 1, 31), 1) == date(2024, 2, 28)


def test_require_indicator_known():
    meta = main.require_indicator("inflation")
    assert meta["source"] == "NBS"


def test_require_indicator_unknown_raises_404():
    with pytest.raises(HTTPException) as exc_info:
        main.require_indicator("not_a_real_indicator")
    assert exc_info.value.status_code == 404


def test_observation_in_rejects_bad_value_type():
    with pytest.raises(ValidationError):
        main.ObservationIn(indicator_id="inflation", obs_date="2025-01-01", value="not-a-number")


def test_observation_in_defaults_source_to_manual():
    obs = main.ObservationIn(indicator_id="inflation", obs_date="2025-01-01", value=34.8)
    assert obs.source == "MANUAL"


def test_store_observation_is_demo_safe_by_default(monkeypatch):
    """Even if a caller asks to commit, writes must stay blocked unless the
    server-side ALLOW_DATA_WRITES flag is explicitly enabled. This is the
    core safety property of the ingestion endpoints."""
    monkeypatch.setattr(main, "ALLOW_DATA_WRITES", False)
    payload = main.ObservationIn(indicator_id="inflation", obs_date="2025-01-01", value=34.8)
    result = main.store_observation(payload, commit=True)
    assert result["committed"] is False
    assert result["action"] == "validated"


def test_store_observation_rejects_unknown_indicator():
    payload = main.ObservationIn(indicator_id="not_a_real_indicator", obs_date="2025-01-01", value=1.0)
    with pytest.raises(HTTPException):
        main.store_observation(payload, commit=False)


def test_store_observation_writes_vintage_before_observation(monkeypatch):
    """The Ledger: a committed write must record a permanent vintage first,
    then touch observations -- never the other way around, so the two
    tables can't drift apart."""
    monkeypatch.setattr(main, "ALLOW_DATA_WRITES", True)
    order = []

    class _Query:
        def __init__(self, name):
            self.name = name

        def select(self, *a, **k): return self
        def eq(self, *a, **k): return self
        def limit(self, *a, **k): return self
        def insert(self, *a, **k): return self
        def update(self, *a, **k): return self

        def execute(self):
            class R:
                data = []
            return R()

    class _SB:
        def table(self, name):
            order.append(name)
            return _Query(name)

    monkeypatch.setattr(main, "supabase_write", _SB())
    payload = main.ObservationIn(indicator_id="inflation", obs_date="2025-01-01", value=34.8)
    result = main.store_observation(payload, commit=True)

    assert result["committed"] is True
    assert order[0] == "observation_vintages"
    assert order[1:] == ["observations", "observations"]


def test_store_observation_vintage_failure_blocks_observations_write(monkeypatch):
    """If the vintage insert fails, observations must never be touched --
    otherwise the Ledger and the current-value table silently drift apart."""
    monkeypatch.setattr(main, "ALLOW_DATA_WRITES", True)
    order = []

    class _FailingVintageQuery:
        def insert(self, *a, **k): return self

        def execute(self):
            raise RuntimeError("vintage insert failed")

    class _SB:
        def table(self, name):
            order.append(name)
            if name == "observation_vintages":
                return _FailingVintageQuery()
            raise AssertionError("observations must not be touched if the vintage insert failed")

    monkeypatch.setattr(main, "supabase_write", _SB())
    payload = main.ObservationIn(indicator_id="inflation", obs_date="2025-01-01", value=34.8)
    with pytest.raises(RuntimeError):
        main.store_observation(payload, commit=True)
    assert order == ["observation_vintages"]


def test_store_observation_stays_demo_safe_without_a_service_key(monkeypatch):
    """ALLOW_DATA_WRITES=true alone must not be enough to write -- without
    SUPABASE_SERVICE_KEY set, supabase_write is None (audit finding #1/#107
    fix: anon is read-only, writes need the service-role key), and this must
    degrade to the normal demo-safe response, not crash on a None client."""
    monkeypatch.setattr(main, "ALLOW_DATA_WRITES", True)
    monkeypatch.setattr(main, "supabase_write", None)
    payload = main.ObservationIn(indicator_id="inflation", obs_date="2025-01-01", value=34.8)
    result = main.store_observation(payload, commit=True)
    assert result["committed"] is False
    assert result["action"] == "validated"


def _append(payload, monkeypatch, commit=False, strict=False, recent=None):
    monkeypatch.setattr(main, "fetch", lambda *a, **k: recent or [])
    return main.append_observation(_FakeRequest(), payload, commit=commit, strict=strict)


def test_append_observation_rejects_implausible_value_when_strict(monkeypatch):
    """Audit #31: /api/v1/observations was the one write path that skipped
    the plausibility layer entirely -- a 1000x unit/scale error (or any
    other gross error the CSV paths already caught) could reach the live
    database through this endpoint even though validate_csv/ingest_csv
    already run the same check_observation() rules. Mirrors ingest_csv: a
    plausibility warning only becomes a hard rejection when the caller
    asks for strict mode."""
    monkeypatch.setattr(main, "ALLOW_DATA_WRITES", True)
    payload = main.ObservationIn(indicator_id="inflation", obs_date="2025-01-01", value=12000.0)
    recent = [{"obs_date": "2024-11-01", "value": 33.9}, {"obs_date": "2024-12-01", "value": 34.8}]
    with pytest.raises(HTTPException) as exc_info:
        _append(payload, monkeypatch, commit=True, strict=True, recent=recent)
    assert exc_info.value.status_code == 422


def test_append_observation_flags_but_writes_a_plausibility_warning(monkeypatch):
    """A warn-level issue (e.g. a large jump) must not block the write --
    only reject on unambiguous errors -- but it must be surfaced to the
    caller, never silently dropped."""
    monkeypatch.setattr(main, "ALLOW_DATA_WRITES", False)
    payload = main.ObservationIn(indicator_id="inflation", obs_date="2025-01-01", value=55.0)
    recent = [{"obs_date": "2024-10-01", "value": 20.0}, {"obs_date": "2024-11-01", "value": 20.5},
              {"obs_date": "2024-12-01", "value": 21.0}]
    body = _append(payload, monkeypatch, commit=True, recent=recent)
    assert body["observation"]["committed"] is False
    assert any("change" in w for w in body["observation"]["warnings"])


def test_writes_actually_enabled_reflects_the_service_key_too():
    """The externally-reported write-status flag must not just echo
    ALLOW_DATA_WRITES -- a deploy with the flag on but no service key
    configured is still demo-safe in practice (audit finding #1/#107:
    the write path needs both), and callers checking this flag deserve
    the truth, not just the config intent."""
    assert main.WRITES_ACTUALLY_ENABLED == (main.ALLOW_DATA_WRITES and main.supabase_write is not None)


def test_analytics_for_handles_empty_series(monkeypatch):
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: [])
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: [])
    result = main.analytics_for("inflation", "2020-01-01", "2024-12-31", periods=3)
    assert result["data_points"] == 0
    assert result["forecast"] == []
    assert result["context"] == {"insufficient_history": True, "observations_available": 0, "minimum_required": 30}


def test_analytics_for_computes_context_even_when_window_has_no_data(monkeypatch):
    """Regression: an indicator whose entire real history falls outside the
    requested start/end window (several historical CBN series added this
    session end before 2020, the default window's start) must still get a
    real Rater context from its full vintage history, not a hardcoded zero."""
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: [])  # nothing in the 2020-2026 window
    full_history = [{"obs_date": f"20{10 + i // 12:02d}-{(i % 12) + 1:02d}-01", "value": float(i)} for i in range(40)]
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: full_history)
    result = main.analytics_for("inflation", "2020-01-01", "2024-12-31", periods=3)
    assert result["data_points"] == 0
    ctx = result["context"]
    assert "insufficient_history" not in ctx
    assert ctx["percentile_rank"]["n"] == 40


def test_analytics_for_computes_rising_trend_and_forecast(monkeypatch):
    series = [
        {"obs_date": "2024-01-01", "value": 10.0},
        {"obs_date": "2024-02-01", "value": 12.0},
        {"obs_date": "2024-03-01", "value": 14.0},
    ]
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: series)
    result = main.analytics_for("inflation", "2024-01-01", "2024-03-31", periods=2)
    assert result["data_points"] == 3
    assert result["trend"]["direction"] == "rising"
    # Audit #96: slope is now regressed on real elapsed days (then
    # converted back via the series' own median gap), not row index, so
    # some real-world deviation from a perfectly even 2.0 is expected
    # here (Jan->Feb is 31 days, Feb->Mar 2024 is 29).
    assert result["trend"]["slope_per_period"] == pytest.approx(2.0, abs=0.1)
    assert len(result["forecast"]) == 2
    # Holt-Winters (short series -> Holt's linear) tracks the upward trend and
    # now carries a 95% prediction interval around each point.
    f0 = result["forecast"][0]
    assert f0["value"] == pytest.approx(16.0, abs=1.0)
    assert f0["lower_95"] < f0["value"] < f0["upper_95"]
    assert result["forecast_model"]["method"] == "holt_linear_trend"


def test_analytics_for_forecast_dates_step_by_real_days_for_daily_series(monkeypatch):
    """Regression for #43: forecast dates used to always advance by
    meta["period_months"] months regardless of frequency -- for a daily
    series (exchange_rate) this meant each forecast step jumped a full
    month into the future while claiming to be the next daily point."""
    series = [
        {"obs_date": "2024-01-01", "value": 1000.0},
        {"obs_date": "2024-01-02", "value": 1001.0},
        {"obs_date": "2024-01-03", "value": 1002.0},
        {"obs_date": "2024-01-04", "value": 1003.0},
    ]
    monkeypatch.setattr(main, "fetch", lambda *a, **k: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *a, **k: series)
    result = main.analytics_for("exchange_rate", "2024-01-01", "2024-01-04", periods=3)
    dates = [f["obs_date"] for f in result["forecast"]]
    assert dates == ["2024-01-05", "2024-01-06", "2024-01-07"]


def test_analytics_for_skips_forecast_for_policy_decision_frequency(monkeypatch):
    """Regression for #43: MPR only changes at irregular MPC meeting
    dates, not on a fixed time interval -- projecting "the next period"
    is meaningless for it, so forecasting is skipped with a reason
    instead of fabricating a number with a misleadingly precise date."""
    series = [
        {"obs_date": "2024-01-01", "value": 18.75},
        {"obs_date": "2024-03-01", "value": 22.75},
        {"obs_date": "2024-05-01", "value": 24.75},
    ]
    monkeypatch.setattr(main, "fetch", lambda *a, **k: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *a, **k: series)
    result = main.analytics_for("mpr", "2024-01-01", "2024-05-01", periods=3)
    assert result["forecast"] == []
    assert result["forecast_model"] is None
    assert result["forecast_skipped_reason"] is not None


def test_get_forecast_endpoint_steps_dates_by_real_days_for_daily_series(monkeypatch):
    """Regression for #43 on the dedicated /api/v1/forecast/{id} endpoint
    (separate code path from analytics_for, same bug)."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    series = [
        {"obs_date": "2024-01-01", "value": 1000.0},
        {"obs_date": "2024-01-02", "value": 1001.0},
        {"obs_date": "2024-01-03", "value": 1002.0},
        {"obs_date": "2024-01-04", "value": 1003.0},
    ]
    monkeypatch.setattr(main, "fetch", lambda *a, **k: series)
    client = TestClient(main.app)
    r = client.get("/api/v1/forecast/exchange_rate", params={"periods": 3})
    assert r.status_code == 200
    dates = [f["obs_date"] for f in r.json()["forecast"]]
    assert dates == ["2024-01-05", "2024-01-06", "2024-01-07"]


def test_get_forecast_endpoint_rejects_policy_decision_frequency(monkeypatch):
    """Regression for #43: MPR forecasting is meaningless (irregular MPC
    meeting dates, not a fixed interval) -- the dedicated endpoint should
    say so with a 422, not return a fabricated forecast."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    series = [
        {"obs_date": "2024-01-01", "value": 18.75},
        {"obs_date": "2024-03-01", "value": 22.75},
        {"obs_date": "2024-05-01", "value": 24.75},
    ]
    monkeypatch.setattr(main, "fetch", lambda *a, **k: series)
    client = TestClient(main.app)
    r = client.get("/api/v1/forecast/mpr")
    assert r.status_code == 422


def test_analytics_for_trend_direction_is_scale_aware_not_fixed_threshold(monkeypatch):
    """Audit #42: a fixed +/-0.05 absolute-slope threshold called a 60% rise
    over the window "stable" for a small-scale series (slope=0.03 here).
    The direction must be judged relative to the series' own magnitude."""
    series = [
        {"obs_date": "2024-01-01", "value": 0.10},
        {"obs_date": "2024-02-01", "value": 0.13},
        {"obs_date": "2024-03-01", "value": 0.16},
    ]
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: series)
    result = main.analytics_for("inflation", "2024-01-01", "2024-03-31", periods=1)
    assert result["trend"]["slope_per_period"] == pytest.approx(0.03, abs=0.002)
    assert result["trend"]["direction"] == "rising"


def test_analytics_for_trend_slope_uses_real_elapsed_time_not_row_index(monkeypatch):
    """Audit #96: regressing on row index (0, 1, 2) instead of each
    observation's real date assumes even spacing. Here the first gap is
    1 day and the second is 100 days, but the value rises by 1 unit
    either way -- row-index regression would fit a flat line of slope 1
    "per index step" and mislabel the long second gap the same as the
    short first one. Regressed on real elapsed time and converted back
    via the series' own median gap (100 days here), the correct
    per-period slope is ~1.5, not 1.0."""
    series = [
        {"obs_date": "2024-01-01", "value": 10.0},
        {"obs_date": "2024-01-02", "value": 11.0},
        {"obs_date": "2024-04-12", "value": 12.0},  # 101 days after day 0
    ]
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: series)
    result = main.analytics_for("inflation", "2024-01-01", "2024-04-30", periods=1)
    assert result["trend"]["slope_per_period"] == pytest.approx(1.5, abs=0.01)


def test_analytics_for_year_over_year_change(monkeypatch):
    series = [
        {"obs_date": "2023-06-01", "value": 20.0},
        {"obs_date": "2024-06-01", "value": 25.0},
    ]
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: series)
    result = main.analytics_for("inflation", "2023-01-01", "2024-12-31", periods=1)
    assert result["year_over_year_change"]["absolute"] == pytest.approx(5.0)
    assert result["year_over_year_change"]["percent"] == pytest.approx(25.0)


def test_analytics_for_yoy_matches_nearest_date_not_exact_string(monkeypatch):
    """Regression for #41: a daily series with no observation on the exact
    calendar date a year prior (e.g. that day fell on a weekend/holiday)
    used to go empty instead of using the closest nearby trading day."""
    series = [
        {"obs_date": "2023-06-02", "value": 20.0},  # 2 days off from the target
        {"obs_date": "2024-06-01", "value": 25.0},
    ]
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: series)
    result = main.analytics_for("exchange_rate", "2023-01-01", "2024-12-31", periods=1)
    assert result["year_over_year_change"] is not None
    assert result["year_over_year_change"]["comparison_date"] == "2023-06-02"


def test_analytics_for_yoy_handles_leap_day_without_500(monkeypatch):
    """Regression for #41: latest_date.replace(year=...) raised ValueError
    for a Feb 29 latest date whose prior year isn't a leap year -- an
    unhandled 500 instead of a graceful fallback to Feb 28."""
    series = [
        {"obs_date": "2023-02-28", "value": 10.0},
        {"obs_date": "2024-02-29", "value": 12.0},  # 2024 is a leap year
    ]
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: series)
    result = main.analytics_for("exchange_rate", "2023-01-01", "2024-12-31", periods=1)  # must not raise
    assert result["year_over_year_change"]["comparison_date"] == "2023-02-28"


def test_analytics_for_refuses_context_on_thin_history(monkeypatch):
    """The Rater's minimum-history rule: gdp_usd, gdp_growth, and mpr are all
    too thin in the real dataset to rate honestly -- confirm the refusal shape
    for each, using analytics_for() directly so this runs with no network."""
    thin_series = [{"obs_date": f"2020-0{i}-01", "value": float(i)} for i in range(1, 6)]  # 5 points
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: thin_series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: thin_series)
    for indicator_id in ("gdp_usd", "gdp_growth", "mpr"):
        result = main.analytics_for(indicator_id, "2020-01-01", "2020-12-31", periods=1)
        assert result["context"] == {
            "insufficient_history": True,
            "observations_available": 5,
            "minimum_required": 30,
        }


def test_analytics_for_context_on_sufficient_history(monkeypatch):
    """A long enough series gets real Rater stats instead of a refusal."""
    series = [{"obs_date": f"2020-{(i % 12) + 1:02d}-01", "value": 100.0 + i} for i in range(40)]
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: series)
    result = main.analytics_for("inflation", "2020-01-01", "2024-12-31", periods=1)
    ctx = result["context"]
    assert "insufficient_history" not in ctx
    assert 0 <= ctx["percentile_rank"]["percentile"] <= 100
    assert math.isfinite(ctx["z_score"]["z_score"])
    assert "significant" in ctx["move_significance"]


def test_analytics_for_degrades_gracefully_when_ledger_rpc_fails(monkeypatch):
    """A Ledger/RPC hiccup must not take down the rest of analytics_for() --
    trend, forecast, and everything else that worked before the Rater existed
    must still return, with context degraded instead of the whole call 500ing."""
    series = [{"obs_date": "2024-01-01", "value": 10.0}, {"obs_date": "2024-02-01", "value": 12.0}]
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)

    def _broken_fetch_as_of(*args, **kwargs):
        raise RuntimeError("RPC unavailable")

    monkeypatch.setattr(main, "fetch_as_of", _broken_fetch_as_of)
    result = main.analytics_for("inflation", "2024-01-01", "2024-03-31", periods=1)
    assert result["data_points"] == 2
    assert result["trend"]["direction"] in ("rising", "falling", "stable")
    assert result["context"] == {"error": "context temporarily unavailable"}


def test_analytics_for_context_flags_outlier_move(monkeypatch):
    """A deliberately placed outlier move should trip move_significance."""
    series = [{"obs_date": f"2020-{(i % 12) + 1:02d}-01", "value": 100.0} for i in range(39)]
    series.append({"obs_date": "2024-01-01", "value": 500.0})  # sharp final jump
    monkeypatch.setattr(main, "fetch", lambda *args, **kwargs: series)
    monkeypatch.setattr(main, "fetch_as_of", lambda *args, **kwargs: series)
    result = main.analytics_for("inflation", "2020-01-01", "2024-12-31", periods=1)
    assert result["context"]["move_significance"]["significant"] is True


# --- Forecasting & time-series engine (forecasting.py) ---


def test_season_length_from_frequency():
    assert forecasting.season_length_for("monthly") == 12
    assert forecasting.season_length_for("quarterly") == 4
    assert forecasting.season_length_for("annual") == 0


def test_holt_winters_detects_seasonality_and_brackets_forecast():
    vals = [100 + 2 * t + 10 * math.sin(2 * math.pi * t / 12) for t in range(48)]
    hw = forecasting.holt_winters(vals, 12, 6)
    assert hw["method"] == "holt_winters_additive"
    assert hw["seasonal"] is True
    for e in hw["forecast"]:
        assert e["lower"] < e["value"] < e["upper"]
    # bands must widen with the horizon
    assert (hw["forecast"][-1]["upper"] - hw["forecast"][-1]["lower"]) > \
           (hw["forecast"][0]["upper"] - hw["forecast"][0]["lower"])


def test_holt_winters_short_series_falls_back_to_linear():
    hw = forecasting.holt_winters([10.0, 11.0, 12.0, 13.0], 12, 3)
    assert hw["method"] == "holt_linear_trend"
    assert hw["seasonal"] is False


def test_holt_winters_forecast_is_damped_not_linear(monkeypatch):
    """Regression for #95: a plain (undamped) trend adds the exact same
    step-to-step increment forever, so later forecast steps keep growing
    by an identical amount no matter how far out they are. The damped
    trend must grow each step by LESS than the one before it."""
    vals = [10.0 * (t + 1) for t in range(20)]  # a strong, steady linear trend
    hw = forecasting.holt_winters(vals, 0, 6)
    steps = [e["value"] for e in hw["forecast"]]
    deltas = [steps[i] - steps[i - 1] for i in range(1, len(steps))]
    # Each later increment must be strictly smaller than the one before --
    # impossible with a plain (undamped) h*trend, where every delta is
    # identical by construction.
    assert all(deltas[i] < deltas[i - 1] for i in range(1, len(deltas)))


def test_seasonal_decompose_recovers_strength():
    vals = [50 + 5 * math.sin(2 * math.pi * t / 4) for t in range(40)]
    d = forecasting.seasonal_decompose(vals, 4)
    assert d["seasonal_detected"] is True
    assert d["seasonal_strength"] > 0.8


def test_seasonal_decompose_rejects_short_series():
    d = forecasting.seasonal_decompose([1.0, 2.0, 3.0], 12)
    assert d["seasonal_detected"] is False


def test_cross_correlation_finds_lead():
    x = [math.sin(t / 3.0) for t in range(60)]
    y = [x[t - 3] if t >= 3 else 0.0 for t in range(60)]  # y lags x by 3
    cc = forecasting.cross_correlation(x, y, 8)
    assert cc["best"]["lag"] == 3
    assert cc["relationship"] == "x_leads_y"
    assert cc["best"]["r"] == pytest.approx(1.0, abs=1e-6)


def test_holt_winters_empty_series_does_not_crash():
    # regression: holt_winters([]) used to raise IndexError
    hw = forecasting.holt_winters([], 12, 6)
    assert hw["method"] == "no_data"
    assert hw["forecast"] == []


def test_cross_correlation_requires_minimum_overlap():
    # regression: a tiny overlap at an extreme lag must not report a spurious r
    cc = forecasting.cross_correlation([1.0, 2.0, 3.0, 4.0, 5.0], [1.0, 2.0, 3.0], 5)
    # only 3 overlapping points -> below min overlap -> no spurious lead
    assert cc["best"]["r"] == 0.0
    # and the lag is capped to half the (shorter) series
    assert cc["max_lag"] <= 1


# --- The Rater: disclosed statistics (forecasting.py) ---


def test_insufficient_history_flags_thin_series():
    refusal = forecasting.insufficient_history(25)
    assert refusal == {"insufficient_history": True, "observations_available": 25, "minimum_required": 30}


def test_insufficient_history_passes_at_minimum():
    assert forecasting.insufficient_history(30) is None
    assert forecasting.insufficient_history(31) is None


def test_percentile_rank_of_the_maximum_is_near_100():
    # mean-rank method: the max of 5 distinct values is (4 below + 0.5 self)/5 * 100
    pr = forecasting.percentile_rank([1.0, 2.0, 3.0, 4.0, 5.0])
    assert pr["value"] == 5.0
    assert pr["percentile"] == 90.0
    assert pr["n"] == 5


def test_percentile_rank_splits_ties_evenly():
    # latest value (3.0) ties with the other 3.0 too -> both count as "tied" (incl. itself):
    # (2 below + 0.5*2 tied)/4 * 100
    pr = forecasting.percentile_rank([1.0, 2.0, 3.0, 3.0])
    assert pr["percentile"] == pytest.approx(75.0)


def test_z_score_of_constant_series_is_zero():
    z = forecasting.z_score([10.0, 10.0, 10.0, 10.0])
    assert z["std_dev"] == 0.0
    assert z["z_score"] == 0.0


def test_z_score_matches_hand_computed_value():
    z = forecasting.z_score([1.0, 2.0, 3.0, 4.0, 10.0])
    assert z["mean"] == pytest.approx(4.0)
    assert z["value"] == 10.0
    assert z["z_score"] > 1.5  # clearly above the pack, exact value depends on sample std-dev


def test_move_significance_flags_an_outlier_jump():
    # steady +1 moves, then one outlier +50 jump at the end
    values = [float(i) for i in range(40)] + [89.0]
    sig = forecasting.move_significance(values)
    assert sig["significant"] is True
    assert sig["z_score"] >= 2.0


def test_move_significance_does_not_flag_steady_series():
    values = [float(i) for i in range(40)]
    sig = forecasting.move_significance(values)
    assert sig["significant"] is False


# --- AI "ask the data" assistant (ai_assistant.py) ---


def test_ai_matches_indicators_from_question():
    ids = ai_assistant.match_indicators(
        "why did the naira weaken while inflation rose?", main.INDICATORS)
    assert "exchange_rate" in ids
    assert "inflation" in ids


def test_ai_key_not_configured_by_default(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ai_assistant.key_configured() is False


def test_ai_build_user_message_embeds_figures():
    msg = ai_assistant.build_user_message("What is inflation?", {"indicators": {"inflation": {"latest": {"value": 15.38}}}})
    assert "15.38" in msg
    assert "What is inflation?" in msg


def test_ask_route_503_without_key(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv("NPE_ASK_ENABLED", "true")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    client = TestClient(main.app)
    r = client.post("/api/v1/ask", json={"question": "What is inflation?"})
    assert r.status_code == 503


def test_ask_disabled_by_default(monkeypatch):
    """Audit #136-139: /ask stays off (regardless of key configuration)
    until explicitly re-enabled with NPE_ASK_ENABLED, so a funded key alone
    can't silently bring back an endpoint pulled for cost/DoS/auth reasons."""
    from fastapi.testclient import TestClient
    monkeypatch.delenv("NPE_ASK_ENABLED", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    client = TestClient(main.app)
    r = client.post("/api/v1/ask", json={"question": "What is inflation?"})
    assert r.status_code == 503
    assert "disabled" in r.json()["detail"].lower()


# --- Automated collection framework (collectors/) ---

def test_collector_normalize_dedups_and_drops_invalid():
    from collectors.base import normalize
    rows = [
        {"indicator_id": "wb_gdp_usd", "obs_date": "2023-01-01", "value": 100.0, "source": "WB"},
        {"indicator_id": "wb_gdp_usd", "obs_date": "2023-01-01", "value": 200.0, "source": "WB"},  # dup, last wins
        {"indicator_id": "bad", "obs_date": "not-a-date", "value": 1, "source": "x"},               # bad date
        {"indicator_id": "inf", "obs_date": "2023-01-01", "value": float("inf"), "source": "x"},     # non-finite
    ]
    clean, dropped, conflicts = normalize(rows)
    assert len(clean) == 1
    assert clean[0]["value"] == 200.0  # uniqueness rule: last write wins
    assert dropped == 2
    assert conflicts == 1  # audit #121: the (wb_gdp_usd, 2023-01-01) value clash is counted


def test_collector_normalize_does_not_count_exact_duplicate_as_conflict():
    """Audit #121: a harmless re-fetch of the exact same row (same value)
    must not be counted as a conflict -- only a genuine value clash should."""
    from collectors.base import normalize
    rows = [
        {"indicator_id": "cfa_buying", "obs_date": "2023-01-01", "value": 2.28, "source": "CBN"},
        {"indicator_id": "cfa_buying", "obs_date": "2023-01-01", "value": 2.28, "source": "CBN"},
    ]
    clean, dropped, conflicts = normalize(rows)
    assert len(clean) == 1
    assert dropped == 0
    assert conflicts == 0


def test_cbn_oil_connector_yields_all_three_series(monkeypatch):
    from collectors import cbn_oil

    payload = [
        {"id": 1, "tyear": 2026, "tmonth": 10, "period": "October 2026",
         "crudeOilPrice": "127.27", "domProd": "1.51", "crudeOilExp": "1.06"},
    ]
    monkeypatch.setattr(cbn_oil.CBNOilConnector, "_get", lambda self: payload)
    rows = list(cbn_oil.CBNOilConnector().fetch())
    assert len(rows) == 3
    by_id = {r["indicator_id"]: r for r in rows}
    assert by_id["cbn_crude_oil_price"]["value"] == pytest.approx(127.27)
    assert by_id["cbn_oil_domestic_production"]["value"] == pytest.approx(1.51)
    assert by_id["cbn_oil_export_volume"]["value"] == pytest.approx(1.06)
    for r in rows:
        assert r["obs_date"] == "2026-10-01"
        assert r["source"] == "CBN"


def test_cbn_oil_connector_skips_null_fields_without_dropping_siblings(monkeypatch):
    from collectors import cbn_oil

    payload = [
        {"id": 2, "tyear": 2020, "tmonth": 3, "period": "March 2020",
         "crudeOilPrice": "33.1", "domProd": None, "crudeOilExp": "0.95"},
    ]
    monkeypatch.setattr(cbn_oil.CBNOilConnector, "_get", lambda self: payload)
    rows = list(cbn_oil.CBNOilConnector().fetch())
    ids = {r["indicator_id"] for r in rows}
    assert ids == {"cbn_crude_oil_price", "cbn_oil_export_volume"}  # domProd skipped, others kept


def test_cbn_daily_oil_connector_converts_date_format(monkeypatch):
    from collectors import cbn_oil

    payload = [
        {"id": 5020, "postDate": "23/11/2026", "crudeOilPrice": "92.8800"},
        {"id": 5019, "postDate": "22/11/2026", "crudeOilPrice": None},  # skipped
    ]
    monkeypatch.setattr(cbn_oil.CBNDailyOilConnector, "_get", lambda self: payload)
    rows = list(cbn_oil.CBNDailyOilConnector().fetch())
    assert len(rows) == 1
    assert rows[0] == {
        "indicator_id": "cbn_crude_oil_price_daily",
        "obs_date": "2026-11-23",
        "value": pytest.approx(92.88),
        "source": "CBN",
    }


def test_cbn_discount_window_connector_merges_naming_variants(monkeypatch):
    from collectors import cbn_discount_window as cdw

    payload = [
        {"id": 1, "ratedate": "05/06/2007", "ratetype": "Standing Lending Rate", "amount": "14.0000"},
        {"id": 2, "ratedate": "19/03/2013", "ratetype": "Standing LendingRate", "amount": "14.5000"},
        {"id": 3, "ratedate": "27/02/2001", "ratetype": "1-7 Day", "amount": "17.0000"},
        {"id": 4, "ratedate": "18/04/2006", "ratetype": "1-7 Days", "amount": "11.0990"},
    ]
    monkeypatch.setattr(cdw.CBNDiscountWindowConnector, "_get", lambda self: payload)
    rows = list(cdw.CBNDiscountWindowConnector().fetch())
    assert len(rows) == 4
    ids = {r["indicator_id"] for r in rows}
    # both naming variants of each series collapse to the same indicator_id
    assert ids == {"cbn_standing_lending_rate", "cbn_repo_rate_1_7d"}


def test_cbn_discount_window_connector_skips_unmapped_and_null(monkeypatch):
    from collectors import cbn_discount_window as cdw

    payload = [
        {"id": 1, "ratedate": "05/06/2007", "ratetype": "Monetary Policy Rate", "amount": "12.5000"},
        {"id": 2, "ratedate": "05/06/2007", "ratetype": "Some Future CBN Rate", "amount": "9.9000"},  # unmapped
        {"id": 3, "ratedate": "05/06/2007", "ratetype": "Standing Deposit Rate", "amount": None},  # null
    ]
    monkeypatch.setattr(cdw.CBNDiscountWindowConnector, "_get", lambda self: payload)
    rows = list(cdw.CBNDiscountWindowConnector().fetch())
    assert len(rows) == 1
    assert rows[0]["indicator_id"] == "mpr"  # backfills the existing indicator directly
    assert rows[0]["value"] == pytest.approx(12.5)


def test_cbn_money_and_credit_connector_handles_annual_era_quirk(monkeypatch):
    from collectors import cbn_macro_indicators as cmi

    payload = [
        {"tyear": 1965, "tmonth": 1965, "moneySupply_M2": "500.00", "currencyInCirculation": "250.00",
         "moneySupply_M3": None, "cbnBills": None, "quasiMoney": "1", "narrowMoney": "1",
         "currencyOutsideBanks": "1", "demandDeposits": "1", "netForeignAssets": "1",
         "netDomesticAssets": "1", "netDomesticCredit": "1", "creditToGovernment": "1",
         "creditToGovernmentFed": None, "mirrorAccounts": None, "creditToPrivateSector": "1",
         "otherAssetsNet": "1", "baseMoney": "1", "bankReserves": "1", "specialInterventionReserves": None},
        {"tyear": 2024, "tmonth": 6, "moneySupply_M2": "500.00", "currencyInCirculation": "250.00",
         "moneySupply_M3": "1", "cbnBills": "1", "quasiMoney": "1", "narrowMoney": "1",
         "currencyOutsideBanks": "1", "demandDeposits": "1", "netForeignAssets": "1",
         "netDomesticAssets": "1", "netDomesticCredit": "1", "creditToGovernment": "1",
         "creditToGovernmentFed": "1", "mirrorAccounts": "1", "creditToPrivateSector": "1",
         "otherAssetsNet": "1", "baseMoney": "1", "bankReserves": "1", "specialInterventionReserves": "1"},
    ]
    monkeypatch.setattr(cmi, "_get", lambda url: payload)
    rows = list(cmi.CBNMoneyAndCreditConnector().fetch())
    ids = {r["indicator_id"] for r in rows}
    assert "cbn_currency_in_circulation" not in ids and "currency_circulation_full" not in ids  # excluded duplicate
    annual_row = next(r for r in rows if r["indicator_id"] == "cbn_money_supply_m2" and r["obs_date"] == "1965-12-31")
    monthly_row = next(r for r in rows if r["indicator_id"] == "cbn_money_supply_m2" and r["obs_date"] == "2024-06-01")
    assert annual_row["value"] == pytest.approx(500.0)
    assert monthly_row["value"] == pytest.approx(500.0)
    # null-heavy fields correctly skipped for the annual-era row only
    assert not any(r["indicator_id"] == "cbn_money_supply_m3" and r["obs_date"] == "1965-12-31" for r in rows)
    assert any(r["indicator_id"] == "cbn_money_supply_m3" and r["obs_date"] == "2024-06-01" for r in rows)


def test_cbn_money_market_connector_excludes_mpr_and_mrr(monkeypatch):
    from collectors import cbn_macro_indicators as cmi

    payload = [
        {"tyear": 2025, "tmonth": 11, "interBankCallRate": "20.00", "mrr": "", "mpr": "27.00",
         "treasuryBill": "16.24", "savingsDeposit": "5.36", "oneMonthDeposit": "12.20",
         "threeMonthsDeposit": "10.33", "sixMonthsDeposit": "8.33", "twelveMonthsDeposit": "10.50",
         "primeLending": "19.04", "maxLending": "32.62"},
    ]
    monkeypatch.setattr(cmi, "_get", lambda url: payload)
    rows = list(cmi.CBNMoneyMarketConnector().fetch())
    ids = {r["indicator_id"] for r in rows}
    assert len(rows) == 9  # 11 fields minus mrr (null) and mpr (deliberately excluded)
    assert "mpr" not in ids
    assert "mrr" not in ids
    assert "cbn_interbank_call_rate" in ids


def test_cbn_ntb_connector_merges_tenor_spelling_variants(monkeypatch):
    from collectors import cbn_securities as cs

    payload = [
        {"auctionDate": "May-15-2024", "tenor": "91", "rateDescription": "Issue", "rate": "17.5000"},
        {"auctionDate": "June-12-2024", "tenor": "91 DAY", "rateDescription": "Issue", "rate": "18.0000"},
        {"auctionDate": "July-10-2024", "tenor": "91Day", "rateDescription": "Issue", "rate": "18.2000"},
    ]
    monkeypatch.setattr(cs, "_get", lambda url: payload)
    rows = list(cs.CBNNTBConnector().fetch())
    assert len(rows) == 3
    assert all(r["indicator_id"] == "cbn_ntb_91d" for r in rows)
    assert rows[0]["obs_date"] == "2024-05-15"


def test_cbn_ntb_connector_excludes_non_issue_and_off_tenor_and_zero_rate(monkeypatch):
    from collectors import cbn_securities as cs

    payload = [
        {"auctionDate": "May-15-2024", "tenor": "91", "rateDescription": "Maginal", "rate": "17.5000"},  # wrong rateDescription
        {"auctionDate": "May-15-2024", "tenor": "49", "rateDescription": "Issue", "rate": "10.0000"},  # off-tenor noise
        {"auctionDate": "May-15-2024", "tenor": "182", "rateDescription": "Issue", "rate": "0.0000"},  # zero rate
    ]
    monkeypatch.setattr(cs, "_get", lambda url: payload)
    rows = list(cs.CBNNTBConnector().fetch())
    assert rows == []


def test_cbn_fgn_bond_connector_excludes_omo_contamination_and_merges_variants(monkeypatch):
    from collectors import cbn_securities as cs

    payload = [
        {"auctionDate": "June-19-2023", "tenor": "49", "auction": "OMO", "rateDescription": "Issue", "rate": "8.0000"},  # contaminated, no "year"
        {"auctionDate": "June-19-2023", "tenor": "10 Year", "rateDescription": "Issue", "rate": "13.9000"},
        {"auctionDate": "July-17-2023", "tenor": "10YEAR", "rateDescription": "Issue", "rate": "14.1000"},
        {"auctionDate": "August-14-2023", "tenor": "10-Year", "rateDescription": "Maginal", "rate": "14.3000"},  # wrong rateDescription
    ]
    monkeypatch.setattr(cs, "_get", lambda url: payload)
    rows = list(cs.CBNFGNBondConnector().fetch())
    assert len(rows) == 2
    assert all(r["indicator_id"] == "cbn_fgn_bond_10y" for r in rows)


def test_cbn_nofr_connector_maps_all_fields_and_dedups_duplicate_dates(monkeypatch):
    """Switched from GetAllNOF_RatesGRAPH (CBN's limited recent-window
    endpoint, only ~18 rows) to the full GetAllNOF_Rates endpoint (157
    rows back to April 2026) -- recovers ~139 days of history this
    connector was silently dropping every day it ran. Also adds 4 richer
    fields (volume, min/max rate, variation range) from the same feed."""
    from collectors import cbn_nofr as nofr

    payload = [
        {"ratedate": "November-23-2026", "nofr": "20.00", "dailyVolume": "4753692.91",
         "minimumRate": "20.00", "maximumRate": "20.25", "dailyVariationRange": "0.25"},
        {"ratedate": "November-22-2026", "nofr": "", "dailyVolume": "1.0",
         "minimumRate": "1.0", "maximumRate": "1.0", "dailyVariationRange": "1.0"},  # nofr blank, skipped
        # Duplicate date (confirmed live, 2 rows share a date) -- last write wins
        {"ratedate": "November-23-2026", "nofr": "21.00", "dailyVolume": "1.0",
         "minimumRate": "1.0", "maximumRate": "1.0", "dailyVariationRange": "1.0"},
    ]
    monkeypatch.setattr(nofr, "_get", lambda url: payload)
    rows = list(nofr.CBNNOFRConnector().fetch())

    nov23 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-11-23"}
    assert nov23 == {
        "cbn_nofr": pytest.approx(21.0),  # 3rd row overwrites the 1st for the same date
        "cbn_nofr_volume": pytest.approx(1.0), "cbn_nofr_min_rate": pytest.approx(1.0),
        "cbn_nofr_max_rate": pytest.approx(1.0), "cbn_nofr_variation_range": pytest.approx(1.0),
    }
    nov22 = {r["indicator_id"] for r in rows if r["obs_date"] == "2026-11-22"}
    assert "cbn_nofr" not in nov22
    assert "cbn_nofr_volume" in nov22


def test_cbn_nofri_connector_maps_fields_and_skips_ramp_up_blanks(monkeypatch):
    """thirtyDay_NOFR/ninetyDay_NOFR/oneEightyDay_NOFR are blank until
    enough days accumulate -- confirmed live, each field's blank count
    matches its own window length exactly, not corruption."""
    from collectors import cbn_nofri as nofri

    payload = [
        {"ratedate": "November-23-2026", "nofrIndex": "1.14069231113", "thirtyDay_NOFR": "20.15",
         "ninetyDay_NOFR": "21.17", "oneEightyDay_NOFR": "22.48", "nofr": ""},
        {"ratedate": "April-13-2026", "nofrIndex": "1.00000000000", "thirtyDay_NOFR": "",
         "ninetyDay_NOFR": "", "oneEightyDay_NOFR": "", "nofr": "22.00"},
    ]
    monkeypatch.setattr(nofri, "_get", lambda url: payload)
    rows = list(nofri.CBNNOFRIConnector().fetch())

    nov23 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-11-23"}
    assert nov23 == {
        "cbn_nofri": pytest.approx(1.14069231113), "cbn_nofr_30d_term": pytest.approx(20.15),
        "cbn_nofr_90d_term": pytest.approx(21.17), "cbn_nofr_180d_term": pytest.approx(22.48),
    }
    apr13 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-04-13"}
    assert apr13 == {"cbn_nofri": pytest.approx(1.0)}  # term rates blank (ramp-up), skipped


def test_cbn_interbank_connector_merges_obb_and_excludes_unmapped(monkeypatch):
    from collectors import cbn_interbank as ib

    payload = [
        {"ratedate": "November-23-2026", "ratetype": "OBB Rate", "weightedaverage": "20.0000"},
        {"ratedate": "November-22-2026", "ratetype": "OBB", "weightedaverage": "19.5000"},  # stray variant, merges
        {"ratedate": "November-23-2026", "ratetype": "Call Rate", "weightedaverage": "20.0000"},
        {"ratedate": "November-23-2026", "ratetype": "4-7 Days", "weightedaverage": "18.0000"},  # unmapped, excluded
        {"ratedate": "November-23-2026", "ratetype": "7-Day", "weightedaverage": ""},  # blank, excluded
    ]
    monkeypatch.setattr(ib, "_get", lambda url: payload)
    rows = list(ib.CBNInterbankRatesConnector().fetch())
    assert len(rows) == 3
    ids = {r["indicator_id"] for r in rows}
    assert ids == {"cbn_obb_rate", "cbn_interbank_call_rate_daily"}
    obb_rows = [r for r in rows if r["indicator_id"] == "cbn_obb_rate"]
    assert len(obb_rows) == 2
    assert {r["obs_date"] for r in obb_rows} == {"2026-11-23", "2026-11-22"}


def test_cbn_interbank_connector_normalizes_comma_decimal_typo(monkeypatch):
    """Regression: 3 real rows (out of 18,084) use a comma as the decimal
    separator (e.g. "16,27"), a data-entry typo, not a thousands separator."""
    from collectors import cbn_interbank as ib

    payload = [{"ratedate": "October-26-2022", "ratetype": "OBB Rate", "weightedaverage": "16,27"}]
    monkeypatch.setattr(ib, "_get", lambda url: payload)
    rows = list(ib.CBNInterbankRatesConnector().fetch())
    assert len(rows) == 1
    assert rows[0]["value"] == pytest.approx(16.27)


def test_cbn_interbank_connector_skips_missing_data_markers_and_handles_percent(monkeypatch):
    """Regression: weightedaverage is messy across 18,084 live rows -- "NIL"/"-"/
    "N"/"NL" are missing-data markers (4,660 rows), some rows have a trailing "%",
    and a handful are genuinely corrupted (e.g. a range string) and must be
    skipped rather than crash the run."""
    from collectors import cbn_interbank as ib

    payload = [
        {"ratedate": "November-23-2026", "ratetype": "OBB Rate", "weightedaverage": "NIL"},
        {"ratedate": "November-22-2026", "ratetype": "OBB Rate", "weightedaverage": "-"},
        {"ratedate": "November-21-2026", "ratetype": "OBB Rate", "weightedaverage": "N"},
        {"ratedate": "November-20-2026", "ratetype": "OBB Rate", "weightedaverage": "NL"},
        {"ratedate": "November-19-2026", "ratetype": "OBB Rate", "weightedaverage": "18.50%"},
        {"ratedate": "November-18-2026", "ratetype": "OBB Rate", "weightedaverage": "3.00-6.00"},
    ]
    monkeypatch.setattr(ib, "_get", lambda url: payload)
    rows = list(ib.CBNInterbankRatesConnector().fetch())
    assert len(rows) == 1
    assert rows[0] == {"indicator_id": "cbn_obb_rate", "obs_date": "2026-11-19", "value": pytest.approx(18.50), "source": "CBN"}


def test_cbn_interbank_connector_drops_values_inconsistent_with_cbn_range(monkeypatch):
    """Regression: 8 rows (out of 18,084) have a weightedaverage that parses
    fine as a number but is a transcription error -- e.g. "222.19" on
    May-03-2002, a stray leading "2" (real value ~22.19). CBN's own `range`
    field for that row corroborates this: dropped only when weightedaverage
    lands more than 3x outside it, never for a legitimate value that's
    merely absent a range (no false drops on ordinary rows)."""
    from collectors import cbn_interbank as ib

    payload = [
        {"ratedate": "May-03-2002", "ratetype": "Call Rate", "weightedaverage": "222.19", "range": "18.7500-31.0000"},
        {"ratedate": "May-02-2002", "ratetype": "Call Rate", "weightedaverage": "22.13", "range": "19.0000-30.0000"},
        {"ratedate": "April-12-2017", "ratetype": "Call Rate", "weightedaverage": "130.0000", "range": "130.0000 - 130.0000"},
    ]
    monkeypatch.setattr(ib, "_get", lambda url: payload)
    rows = list(ib.CBNInterbankRatesConnector().fetch())
    assert len(rows) == 2
    dates = {r["obs_date"]: r["value"] for r in rows}
    assert dates == {"2002-05-02": pytest.approx(22.13), "2017-04-12": pytest.approx(130.0)}


def test_cbn_exchange_rates_connector_normalizes_currency_labels(monkeypatch):
    """Currency labels are messy across 25 years of CBN data: whitespace,
    a pre/post-2012 naming change (KRONER/KRONA), singular/plural drift
    (POUND/POUNDS STERLING), and an alternate full name (JAPANESE YEN).
    NAIRA/POESO are noise, not real currencies, and must be excluded."""
    from collectors import cbn_exchange_rates as fx

    payload = [
        {"ratedate": "2026-11-23", "currency": "US DOLLAR", "buyingrate": "1393.0109", "centralrate": "1393.5109", "sellingrate": "1394.0109"},
        {"ratedate": "2012-08-28", "currency": "POUND STERLING", "buyingrate": "1.0", "centralrate": "2.0", "sellingrate": "3.0"},
        {"ratedate": "2008-03-07", "currency": "DANISH KRONER", "buyingrate": "1.0", "centralrate": "2.0", "sellingrate": "3.0"},
        {"ratedate": "2012-08-16", "currency": "JAPANESE YEN", "buyingrate": "1.0", "centralrate": "2.0", "sellingrate": "3.0"},
        {"ratedate": "2012-08-07", "currency": "CFA ", "buyingrate": "1.0", "centralrate": "2.0", "sellingrate": "3.0"},
        {"ratedate": "2008-10-31", "currency": "NAIRA", "buyingrate": "1.0", "centralrate": "1.0", "sellingrate": "1.0"},
        {"ratedate": "2004-12-10", "currency": "POESO", "buyingrate": "1.0", "centralrate": "1.0", "sellingrate": "1.0"},
    ]
    monkeypatch.setattr(fx, "_get", lambda url: payload)
    rows = list(fx.CBNExchangeRatesConnector().fetch())
    ids = {r["indicator_id"] for r in rows}
    assert "gbp_buying" in ids and "dkk_buying" in ids and "jpy_buying" in ids and "cfa_buying" in ids
    assert not any(i.startswith("naira") or i.startswith("poeso") for i in ids)
    usd_rows = {r["indicator_id"]: r["value"] for r in rows if r["indicator_id"].startswith("usd_") or r["indicator_id"] == "exchange_rate"}
    assert usd_rows == {"usd_buying": pytest.approx(1393.0109), "usd_central": pytest.approx(1393.5109), "usd_selling": pytest.approx(1394.0109), "exchange_rate": pytest.approx(1393.5109)}


def test_cbn_exchange_rates_connector_skips_malformed_numeric_field(monkeypatch):
    from collectors import cbn_exchange_rates as fx

    payload = [{"ratedate": "2026-11-23", "currency": "EURO", "buyingrate": "1500.0", "centralrate": "garbled", "sellingrate": "1502.0"}]
    monkeypatch.setattr(fx, "_get", lambda url: payload)
    rows = list(fx.CBNExchangeRatesConnector().fetch())
    ids = {r["indicator_id"] for r in rows}
    assert ids == {"eur_buying", "eur_selling"}


def test_cbn_nfem_connector_maps_all_fields_and_skips_blanks(monkeypatch):
    from collectors import cbn_nfem as nfem

    payload = [
        {
            "ratedate": "November-23-2026", "closingrate": "1393.0000", "highestrate": "1403.0000",
            "lowestrate": "1390.2000", "weightedAvgRate": "1394.0125", "simpleAvgRate": "1394.7451",
            "noOfDeals": "459", "noOfDeals_InterBank": "223",
            "nfeM_Total_Turnover": "1965128275.8500", "interBank_Total_Turnover": "931232671.1300",
        },
        {
            "ratedate": "December-02-2024", "closingrate": "1660.0000", "highestrate": "1678.0000",
            "lowestrate": "1650.0000", "weightedAvgRate": "1661.1225", "simpleAvgRate": "1662.7719",
            "noOfDeals": "0", "noOfDeals_InterBank": "", "nfeM_Total_Turnover": "", "interBank_Total_Turnover": "",
        },
    ]
    monkeypatch.setattr(nfem, "_get", lambda url: payload)
    rows = list(nfem.CBNNFEMConnector().fetch())
    full_day = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-11-23"}
    assert full_day == {
        "nfem_closing": pytest.approx(1393.0), "nfem_highest": pytest.approx(1403.0),
        "nfem_lowest": pytest.approx(1390.2), "nfem_weighted_avg": pytest.approx(1394.0125),
        "nfem_simple_avg": pytest.approx(1394.7451), "nfem_deals_count": pytest.approx(459.0),
        "nfem_deals_count_interbank": pytest.approx(223.0), "nfem_total_turnover": pytest.approx(1965128275.85),
        "nfem_interbank_turnover": pytest.approx(931232671.13),
    }
    partial_day = {r["indicator_id"] for r in rows if r["obs_date"] == "2024-12-02"}
    assert partial_day == {"nfem_closing", "nfem_highest", "nfem_lowest", "nfem_weighted_avg", "nfem_simple_avg", "nfem_deals_count"}


def test_cbn_financial_data_connector_maps_all_fields_and_skips_blanks(monkeypatch):
    from collectors import cbn_financial_data as fd

    payload = [
        {
            "recDate": "24/11/2026", "opeBal": "217257.6900", "rediscBills": "0.0000",
            "slFacility": "0.0000", "sdFacility": "3659692.9100", "repo": "0.0000",
            "revRepo": "0.0000", "omoSales": "0.0000", "omoRepay": "1887625.0600",
            "pmSales": "0.0000", "pmRepay": "0.0000", "crr": "0.0000", "netWdas": "0.0000",
            "statAlloc": "0.0000", "jvCash": "0.0000", "netClr": "0.0000",
            "ndicPrem": "0.0000", "oMajor": "0.0000",
        },
        {
            "recDate": "02/11/2009", "opeBal": "69012.7400", "rediscBills": "",
            "slFacility": "8500.0000", "sdFacility": None,
        },
    ]
    monkeypatch.setattr(fd, "_get", lambda url: payload)
    rows = list(fd.CBNFinancialDataConnector().fetch())

    full_day = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-11-24"}
    assert full_day == {
        "cbn_banks_opening_balance": pytest.approx(217257.69), "cbn_rediscounted_bills": pytest.approx(0.0),
        "cbn_standing_lending_facility_flow": pytest.approx(0.0), "cbn_standing_deposit_facility_flow": pytest.approx(3659692.91),
        "cbn_repo_flow": pytest.approx(0.0), "cbn_reverse_repo_flow": pytest.approx(0.0),
        "cbn_omo_sales": pytest.approx(0.0), "cbn_omo_repayment": pytest.approx(1887625.06),
        "cbn_primary_market_sales": pytest.approx(0.0), "cbn_primary_market_repayment": pytest.approx(0.0),
        "cbn_crr_flow": pytest.approx(0.0), "cbn_net_wdas": pytest.approx(0.0),
        "cbn_statutory_allocations": pytest.approx(0.0), "cbn_jv_cash_call": pytest.approx(0.0),
        "cbn_net_clearing": pytest.approx(0.0), "cbn_ndic_premium": pytest.approx(0.0),
        "cbn_other_major_flow": pytest.approx(0.0),
    }
    partial_day = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2009-11-02"}
    assert partial_day == {"cbn_banks_opening_balance": pytest.approx(69012.74), "cbn_standing_lending_facility_flow": pytest.approx(8500.0)}


def test_cbn_omo_connector_aggregates_per_auction_date(monkeypatch):
    """OMO's tenor field is too continuous/messy (299 distinct day-counts)
    for a fixed-bucket scheme -- instead this aggregates across whatever
    tenors were offered on each auction date."""
    from collectors import cbn_omo as omo

    payload = [
        # 2026-11-10: two tenors, both real rates -- sums + averages
        {"auctionDate": "November-10-2026", "rateDescription": "Issue", "tenor": "91",
         "totalSubscription": "100.0", "totalSuccessful": "80.0", "amtOffered": "90.0",
         "totalAmtRepaid": "10.0", "netValue": "70.0", "rate": "17.0000"},
        {"auctionDate": "November-10-2026", "rateDescription": "Issue", "tenor": "182",
         "totalSubscription": "50.0", "totalSuccessful": "40.0", "amtOffered": "",
         "totalAmtRepaid": "5.0", "netValue": "35.0", "rate": "19.0000"},
        # Non-Issue row for the same date, must be excluded entirely
        {"auctionDate": "November-10-2026", "rateDescription": "Stop", "tenor": "91",
         "totalSubscription": "999.0", "totalSuccessful": "999.0", "amtOffered": "999.0",
         "totalAmtRepaid": "999.0", "netValue": "999.0", "rate": "99.0000"},
        # 2026-11-03: a single tenor with rate 0 (no real bids) -- rate must be omitted
        {"auctionDate": "November-03-2026", "rateDescription": "Issue", "tenor": "35",
         "totalSubscription": "20.0", "totalSuccessful": "0.0", "amtOffered": "20.0",
         "totalAmtRepaid": "0.0", "netValue": "0.0", "rate": "0.0000"},
    ]
    monkeypatch.setattr(omo, "_get", lambda url: payload)
    rows = list(omo.CBNOMOConnector().fetch())

    day1 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-11-10"}
    # Audit #120: weighted by totalSuccessful (80.0 @ 17% + 40.0 @ 19%),
    # not the plain mean (18.0) -- the 91-day tenor sold twice as much as
    # the 182-day one, so it should count twice as much toward the average.
    assert day1 == {
        "cbn_omo_total_subscription": pytest.approx(150.0), "cbn_omo_total_successful": pytest.approx(120.0),
        "cbn_omo_amt_offered": pytest.approx(90.0), "cbn_omo_total_repaid": pytest.approx(15.0),
        "cbn_omo_net_value": pytest.approx(105.0),
        "cbn_omo_rate_avg": pytest.approx((17.0 * 80.0 + 19.0 * 40.0) / 120.0),
    }
    day2 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-11-03"}
    assert "cbn_omo_rate_avg" not in day2
    assert day2["cbn_omo_total_subscription"] == pytest.approx(20.0)


def test_cbn_omo_rate_avg_falls_back_to_plain_mean_when_no_successful_amounts(monkeypatch):
    """Regression for #120: if every tenor on a date has a real rate but a
    blank/zero totalSuccessful (so nothing to weight by), the weighted
    average must fall back to the plain mean instead of silently
    reporting 0 (division by a zero total weight)."""
    from collectors import cbn_omo as omo

    payload = [
        {"auctionDate": "November-10-2026", "rateDescription": "Issue", "tenor": "91",
         "totalSubscription": "100.0", "totalSuccessful": "", "amtOffered": "90.0",
         "totalAmtRepaid": "10.0", "netValue": "70.0", "rate": "17.0000"},
        {"auctionDate": "November-10-2026", "rateDescription": "Issue", "tenor": "182",
         "totalSubscription": "50.0", "totalSuccessful": "0.0", "amtOffered": "",
         "totalAmtRepaid": "5.0", "netValue": "35.0", "rate": "19.0000"},
    ]
    monkeypatch.setattr(omo, "_get", lambda url: payload)
    rows = {r["indicator_id"]: r["value"] for r in omo.CBNOMOConnector().fetch()}
    assert rows["cbn_omo_rate_avg"] == pytest.approx(18.0)


def test_cbn_nominal_gdp_connector_annual_vs_quarterly_and_field_mapping(monkeypatch):
    """1981-2009 has only Annual rows; 2010-2024 has both Annual and
    Q1-Q4 rows for the same year, which would collide on obs_date if both
    were kept. Quarterly is used for 2010+, Annual only as a pre-2010
    fallback -- the 2010+ Annual row must be skipped entirely. Dates are
    quarter-END/annual-Dec31 (audit #84), matching every other gdp_*
    series -- this used to be the one quarter-start holdout."""
    from collectors import cbn_nominal_gdp as gdp

    payload = [
        # Pre-2010: only Annual exists, must be kept
        {"tyear": "2005", "period": "Annual", "agriculture": "100.0", "gdPatCurrentBasicPrices": "500.0"},
        # 2010+: Annual row must be skipped (quarterly rows cover it)
        {"tyear": "2024", "period": "Annual", "agriculture": "999.0", "gdPatCurrentBasicPrices": "999.0"},
        {"tyear": "2024", "period": "Q1", "agriculture": "10137.04", "gdPatCurrentBasicPrices": "58855.14"},
        {"tyear": "2024", "period": "Q3", "agriculture": "", "gdPatCurrentBasicPrices": "60000.0"},
    ]
    monkeypatch.setattr(gdp, "_get", lambda url: payload)
    rows = list(gdp.CBNNominalGDPConnector().fetch())

    by_date = {}
    for r in rows:
        by_date.setdefault(r["obs_date"], {})[r["indicator_id"]] = r["value"]

    assert by_date["2005-12-31"] == {"gdp_cp_agriculture": pytest.approx(100.0), "gdp_cp_basic_prices": pytest.approx(500.0)}
    assert by_date["2024-03-31"] == {"gdp_cp_agriculture": pytest.approx(10137.04), "gdp_cp_basic_prices": pytest.approx(58855.14)}
    # Q3: blank agriculture skipped per-field, basic_prices still present
    assert by_date["2024-09-30"] == {"gdp_cp_basic_prices": pytest.approx(60000.0)}
    assert "2024-03-31" in by_date and len([d for d in by_date if d.startswith("2024")]) == 2  # Annual(999) never landed


def test_cbn_nominal_gdp_connector_drops_net_taxes_inconsistent_with_identity(monkeypatch):
    """Regression: basic_prices + net_taxes_on_products == market_prices is a
    hard national-accounts identity, true in 103 of 104 live rows. The one
    exception (2023 Q4) has netTaxesOnProducts="176023.00" vs an expected
    ~1760.22 -- a dropped decimal point in CBN's raw feed. Only the
    corrupted field should be dropped; basic_prices/market_prices (which
    are consistent with each other) must still be kept."""
    from collectors import cbn_nominal_gdp as gdp

    payload = [
        {"tyear": "2023", "period": "Q4", "gdPatCurrentBasicPrices": "65908.26",
         "netTaxesOnProducts": "176023.00", "gdPatCurrentMarketPrices": "67668.48"},
        {"tyear": "2023", "period": "Q3", "gdPatCurrentBasicPrices": "60658.60",
         "netTaxesOnProducts": "1395.76", "gdPatCurrentMarketPrices": "62054.36"},
    ]
    monkeypatch.setattr(gdp, "_get", lambda url: payload)
    rows = list(gdp.CBNNominalGDPConnector().fetch())

    q4 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2023-12-31"}
    assert q4 == {"gdp_cp_basic_prices": pytest.approx(65908.26), "gdp_cp_market_prices": pytest.approx(67668.48)}
    q3 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2023-09-30"}
    assert q3["gdp_cp_net_taxes_on_products"] == pytest.approx(1395.76)  # consistent row: kept


def test_cbn_real_gdp_connector_quarter_end_dates_and_reused_ids(monkeypatch):
    """Mirrors the Nominal GDP connector's annual/quarterly collision
    avoidance, with quarter-END dates (matching the existing
    gdp_agriculture/etc ids' established convention) so refreshing those
    7 reused ids correctly overwrites their existing rows instead of
    creating parallel duplicates."""
    from collectors import cbn_real_gdp as rgdp

    payload = [
        {"tyear": "2005", "period": "Annual", "agriculture": "100.0", "gdPatCurrentBasicPrices": "500.0"},
        {"tyear": "2024", "period": "Annual", "agriculture": "999.0", "gdPatCurrentBasicPrices": "999.0"},
        {"tyear": "2024", "period": "Q1", "agriculture": "3851.89", "gdPatCurrentBasicPrices": "18278.21",
         "netTaxesOnProducts": "218.96", "gdPatCurrentMarketPrices": "18497.17"},
    ]
    monkeypatch.setattr(rgdp, "_get", lambda url: payload)
    rows = list(rgdp.CBNRealGDPConnector().fetch())

    by_date = {}
    for r in rows:
        by_date.setdefault(r["obs_date"], {})[r["indicator_id"]] = r["value"]

    assert by_date["2005-12-31"] == {"gdp_agriculture": pytest.approx(100.0), "gdp_real_basic_prices": pytest.approx(500.0)}
    q1 = by_date["2024-03-31"]
    assert q1["gdp_agriculture"] == pytest.approx(3851.89)  # reused existing id, not a new gdp_real_ id
    assert q1["gdp_real_basic_prices"] == pytest.approx(18278.21)
    assert q1["gdp_real_net_taxes_on_products"] == pytest.approx(218.96)  # identity holds, kept
    assert len([d for d in by_date if d.startswith("2024")]) == 1  # Annual(999) never landed


def test_cbn_inflation_connector_maps_all_fields_and_formats_dates(monkeypatch):
    """Refreshes 8 existing NBS indicator ids (confirmed same source via
    exact value match against the live DB) -- no new ids, just freshness."""
    from collectors import cbn_inflation as infl

    payload = [
        {"tyear": 2026, "tmonth": 3, "allItemsYearOn": "15.38", "allItemsAverage": "20.05",
         "foodYearOn": "14.31", "foodAverage": "18.21", "allItemsLessFrmProdYearOn": "15.66",
         "allItemsLessFrmProdAverage": "20.86", "allItemsLessFrmProdAndEnergyYearOn": "16.21",
         "allItemsLessFrmProdAndEnergyAvg": "21.09"},
        {"tyear": 2026, "tmonth": 10, "allItemsYearOn": "14.06", "allItemsAverage": ""},
    ]
    monkeypatch.setattr(infl, "_get", lambda url: payload)
    rows = list(infl.CBNInflationConnector().fetch())

    march = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-03-01"}
    assert march == {
        "inflation": pytest.approx(15.38), "inflation_avg": pytest.approx(20.05),
        "inflation_food": pytest.approx(14.31), "inflation_food_avg": pytest.approx(18.21),
        "inflation_core": pytest.approx(15.66), "inflation_core_avg": pytest.approx(20.86),
        "inflation_core_energy": pytest.approx(16.21), "inflation_core_energy_avg": pytest.approx(21.09),
    }
    # single-digit month formatted with leading zero; blank field skipped per-field
    october = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-10-01"}
    assert october == {"inflation": pytest.approx(14.06)}


def test_cbn_int_payments_connector_skips_zero_total_only_when_implausible(monkeypatch):
    """total==0 while loc/remit/debt are substantial that same month is a
    reporting gap (confirmed: 12 live rows, all 2021), not a genuine zero
    -- but loc/remit/debt themselves are legitimately zero elsewhere in
    the series and must NOT be dropped just for being zero."""
    from collectors import cbn_int_payments as ip

    payload = [
        # Reporting gap: total==0 but components are substantial -> total dropped
        {"payDate": "31/10/2021", "loc": "28166758.97", "remit": "51744067.49", "debt": "85230779.22", "total": "0.00"},
        # Genuine zero debt service that month -> debt kept as a real 0
        {"payDate": "30/11/2020", "loc": "77476113.30", "remit": "92200548.05", "debt": "0.00", "total": "169676661.35"},
        # Normal row, recent convention: total == sum
        {"payDate": "31/01/2026", "loc": "41049830.07", "remit": "107469745.76", "debt": "256807122.54", "total": "405326698.37"},
    ]
    monkeypatch.setattr(ip, "_get", lambda url: payload)
    rows = list(ip.CBNIntPaymentsConnector().fetch())

    oct2021 = {r["indicator_id"] for r in rows if r["obs_date"] == "2021-10-31"}
    assert "cbn_int_payments_total" not in oct2021
    assert oct2021 == {"cbn_letters_of_credit", "cbn_total_direct_remittances", "cbn_debt_service_payments"}

    nov2020 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2020-11-30"}
    assert nov2020["cbn_debt_service_payments"] == pytest.approx(0.0)  # kept, not dropped

    jan2026 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-01-31"}
    assert jan2026["cbn_int_payments_total"] == pytest.approx(405326698.37)


def test_cbn_monthly_avg_fx_connector_maps_all_fields_and_skips_blanks(monkeypatch):
    """bdcDollar (bureau-de-change/parallel market rate) is the genuinely
    new field here -- nowhere else on the platform tracks the parallel
    market. daswdasDollar is blank for real historical-regime reasons
    (74/208 live rows), skipped per-field without dropping the rest."""
    from collectors import cbn_monthly_avg_fx as mavg

    payload = [
        {"tyear": 2021, "tmonth": 4, "daswdasDollar": "", "ifemDollar": "381.00", "bdcDollar": "481.60",
         "pounds": "527.48", "euro": "456.43", "cfaFr": "0.69"},
        {"tyear": 2004, "tmonth": 1, "daswdasDollar": "136.08", "ifemDollar": "137.76", "bdcDollar": "147.65",
         "pounds": "247.93", "euro": "171.67", "cfaFr": "0.16"},
    ]
    monkeypatch.setattr(mavg, "_get", lambda url: payload)
    rows = list(mavg.CBNMonthlyAvgFXConnector().fetch())

    april2021 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2021-04-01"}
    assert "cbn_usd_wdas_rate" not in april2021  # blank, skipped
    assert april2021 == {
        "cbn_usd_ifem_rate": pytest.approx(381.00), "cbn_usd_bdc_rate": pytest.approx(481.60),
        "cbn_gbp_monthly_avg": pytest.approx(527.48), "cbn_eur_monthly_avg": pytest.approx(456.43),
        "cbn_cfa_monthly_avg": pytest.approx(0.69),
    }
    jan2004 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2004-01-01"}
    assert jan2004["cbn_usd_wdas_rate"] == pytest.approx(136.08)
    assert jan2004["cbn_usd_bdc_rate"] == pytest.approx(147.65)


def test_cbn_reserves_connector_scales_to_usd_billions_and_keeps_percent_asis(monkeypatch):
    """Refreshes 4 existing ids (fx_reserves/reserves_liquid/reserves_
    blocked/reserves_block_pct). The feed's gross/liquid/blocked are raw
    USD; existing data is in USD Billions, so these are divided by 1e9.
    blockPercent is already a plain percent on both sides -- no scaling."""
    from collectors import cbn_reserves as res

    payload = [
        {"moveDate": "23/11/2026", "gross": "54358521234.2800", "liquid": "53866389255.2100",
         "blocked": "492131979.0700", "blockPercent": "0.9100"},
        {"moveDate": "22/11/2026", "gross": "54000000000.0000", "liquid": "", "blocked": "0.0000", "blockPercent": "0.0000"},
    ]
    monkeypatch.setattr(res, "_get", lambda url: payload)
    rows = list(res.CBNReservesConnector().fetch())

    nov23 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-11-23"}
    assert nov23 == {
        "fx_reserves": pytest.approx(54.3585212342800, rel=1e-6),
        "reserves_liquid": pytest.approx(53.8663892552100, rel=1e-6),
        "reserves_blocked": pytest.approx(0.4921319790700, rel=1e-6),
        "reserves_block_pct": pytest.approx(0.91),
    }
    nov22 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2026-11-22"}
    assert "reserves_liquid" not in nov22  # blank, skipped
    assert nov22["reserves_blocked"] == pytest.approx(0.0)  # genuine zero, kept


def test_cbn_assets_liabilities_connector_maps_fields_and_handles_gaps(monkeypatch):
    """Refreshes 4 existing ids (cbn_total_assets/cbn_total_liabilities/
    cbn_gold/cbn_currency_issued, confirmed same source via exact value
    match) plus 19 new ones. cbnInstruments is blank for 166/229 live
    rows -- introduced partway through the dataset's history, skipped
    per-field. 4 live rows share an exact date -- last-write-wins."""
    from collectors import cbn_assets_liabilities as al

    payload = [
        {"payDate": "30/11/2023", "gold": "1319505729.0000", "convertible": "26587373902.0000",
         "cbnInstruments": "14763351573.0000", "totalAss": "81041451311.0000", "totalLia": "81041451311.0000",
         "cinC": "3348147818.0000"},
        {"payDate": "31/01/2005", "gold": "19009.0000", "convertible": "2571287235.0000",
         "cbnInstruments": "", "totalAss": "3488065553.0000", "totalLia": "3488065554.0000", "cinC": "522327945.0000"},
        # Duplicate date -- last write wins
        {"payDate": "30/11/2023", "gold": "999.0000", "convertible": "999.0000",
         "cbnInstruments": "999.0000", "totalAss": "999.0000", "totalLia": "999.0000", "cinC": "999.0000"},
    ]
    monkeypatch.setattr(al, "_get", lambda url: payload)
    rows = list(al.CBNAssetsLiabilitiesConnector().fetch())

    nov2023 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2023-11-30"}
    assert nov2023["cbn_gold"] == pytest.approx(999.0)  # 3rd row overwrites the 1st
    assert nov2023["cbn_total_assets"] == pytest.approx(999.0)
    assert nov2023["cbn_currency_issued"] == pytest.approx(999.0)

    jan2005 = {r["indicator_id"] for r in rows if r["obs_date"] == "2005-01-31"}
    assert "cbn_instruments_outstanding" not in jan2005  # blank, skipped
    assert "cbn_gold" in jan2005  # other fields for that date still present


def test_cbn_five_year_statement_connector_combines_both_endpoints(monkeypatch):
    """Combines GetAllFiveYearStatement (1972-2012) and
    GetAllFiveYearStatementPre1972 (1960-1971) into one series. Refreshes
    5 existing ids (confirmed same source via exact value match) plus 29
    new ones. "appro" is never yielded even when present -- it's not
    displayed anywhere on CBN's own page and is blank in all live rows."""
    from collectors import cbn_five_year_statement as fys

    payload_main = [
        {"date": "31 December, 2012", "year": "2012", "extReserve": "6994308.0000",
         "holdingsSDR": "399753.0000", "totalAss": "13200475.0000", "subLia": "12996798.0000",
         "totalLia": "13200475.0000", "surplus": "100386.0000", "totalIncome": "305606.0000",
         "appro": ""},
    ]
    payload_pre1972 = [
        {"date": "31 December, 1960", "year": "1960", "extReserve": "77561.0000",
         "holdingsSDR": "", "totalAss": "82444.0000", "subLia": "80993.0000",
         "totalLia": "82444.0000", "surplus": "1188.0000", "totalIncome": "1188.0000",
         "appro": "999.0000"},  # even if present, must never be yielded
    ]

    def fake_get(url):
        if url == fys.URL_MAIN:
            return payload_main
        if url == fys.URL_PRE1972:
            return payload_pre1972
        raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr(fys, "_get", fake_get)
    rows = list(fys.CBNFiveYearStatementConnector().fetch())

    y2012 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "2012-12-31"}
    assert y2012 == {
        "cbn_annual_ext_reserve": pytest.approx(6994308.0), "cbn_annual_sdr_holdings": pytest.approx(399753.0),
        "cbn_annual_total_assets": pytest.approx(13200475.0), "cbn_annual_liabilities_subtotal": pytest.approx(12996798.0),
        "cbn_annual_total_liabilities_equity": pytest.approx(13200475.0), "cbn_annual_surplus": pytest.approx(100386.0),
        "cbn_annual_total_income": pytest.approx(305606.0),
    }
    y1960 = {r["indicator_id"]: r["value"] for r in rows if r["obs_date"] == "1960-12-31"}
    assert "cbn_annual_sdr_holdings" not in y1960  # blank, skipped
    assert all(v != pytest.approx(999.0) for v in y1960.values())  # "appro"=999 never surfaces under any id


def _make_cpi_workbook(title_row=1, old_era_header=False):
    """Builds a minimal Table-5 workbook matching one of NBS's two
    confirmed layouts. old_era_header=True reproduces the pre-rebase file
    (title 6 rows lower, "Food"/"All Items" header split across two rows)
    -- both have identical column positions (B=state, C/D=12mo-ago,
    E/F=prior month, G/H=current month Food/All Items)."""
    import datetime
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Table-5"

    r = title_row
    ws.cell(r, 1, "Table 5 Combined Urban And Rural State Consumer Price Index")
    r += 1
    ws.cell(r, 2, "(Base Period: 2024 = 100)")
    r += 1
    date_row = r
    ws.cell(date_row, 3, datetime.datetime(2024, 11, 1))
    ws.cell(date_row, 5, datetime.datetime(2025, 9, 1))
    ws.cell(date_row, 7, datetime.datetime(2025, 10, 3))  # stray non-day-1 glitch
    r += 1
    header_row = r
    ws.cell(header_row, 2, "State")
    if old_era_header:
        ws.cell(header_row, 3, "Food")
        ws.cell(header_row, 4, "All")
        r += 1
        ws.cell(r, 4, "Items")
    else:
        ws.cell(header_row, 3, "Food")
        ws.cell(header_row, 4, "All Items")
    r += 1
    data_row = r
    ws.cell(data_row, 2, "Lagos")
    ws.cell(data_row, 3, 140.0)
    ws.cell(data_row, 4, 150.0)
    ws.cell(data_row, 5, 142.0)
    ws.cell(data_row, 6, 152.0)
    ws.cell(data_row, 7, 145.0)
    ws.cell(data_row, 8, 155.0)
    r += 1
    ws.cell(r, 2, "Nassarawa")  # alternate spelling, must map to nasarawa
    ws.cell(r, 3, 100.0)
    ws.cell(r, 4, 110.0)
    ws.cell(r, 5, 101.0)
    ws.cell(r, 6, 111.0)
    ws.cell(r, 7, 102.0)
    ws.cell(r, 8, 112.0)
    r += 1
    ws.cell(r, 2, "Atlantis")  # unmapped state, must be skipped not crash
    ws.cell(r, 3, 1.0)
    ws.cell(r, 4, 1.0)
    ws.cell(r, 5, 1.0)
    ws.cell(r, 6, 1.0)
    ws.cell(r, 7, 1.0)
    ws.cell(r, 8, 1.0)
    r += 1
    ws.cell(r, 2, "      Note:   Indices may not be used for inter-state comparison")
    r += 1
    ws.cell(r, 2, None)  # trailing blank row

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_nbs_get_retries_past_a_transient_failure(monkeypatch):
    """Diagnosed in production: DNS resolution itself hung for 4-9x the
    stated urlopen timeout, so urlopen's own timeout argument doesn't
    reliably bound wall-clock time -- _get() must retry rather than trust
    a single attempt, and must eventually give up and raise if every
    attempt fails."""
    from collectors import nbs_cpi_state as nbs

    calls = []

    def flaky(url, timeout):
        calls.append(url)
        if len(calls) < 3:
            raise TimeoutError("simulated hang")
        return b"ok"

    monkeypatch.setattr(nbs, "_get_once", flaky)
    monkeypatch.setattr(nbs.time, "sleep", lambda s: None)

    assert nbs._get("http://x", timeout=1.0, attempts=3, backoff=0.01) == b"ok"
    assert len(calls) == 3

    calls.clear()
    with pytest.raises(TimeoutError):
        nbs._get("http://x", timeout=1.0, attempts=2, backoff=0.01)
    assert len(calls) == 2


def test_nbs_cpi_state_connector_new_era_layout(monkeypatch):
    """New-era files (post Nov-2024 rebasing): title at row 1, single
    header row, data starts row 5. Only the 3 index-level date columns are
    collected (12mo-ago, prior-month, current-month) -- not %-changes."""
    from collectors import nbs_cpi_state as nbs

    xlsx_bytes = _make_cpi_workbook(title_row=1, old_era_header=False)
    resources = {"resources": [
        {"title": "October 2025 CPI Tables", "filename": "cpi_1New_Oct25.xlsx", "url": "http://x/cpi.xlsx"},
    ]}

    def fake_get(url, timeout=90.0):
        if url == nbs.RESOURCES_URL:
            import json
            return json.dumps(resources).encode()
        assert url == "http://x/cpi.xlsx"
        return xlsx_bytes

    monkeypatch.setattr(nbs, "_get", fake_get)
    rows = list(nbs.NBSCPIStateConnector().fetch())

    by_id = {(r["indicator_id"], r["obs_date"]): r["value"] for r in rows}
    assert by_id[("nbs_cpi_lagos_food", "2024-11-01")] == pytest.approx(140.0)
    assert by_id[("nbs_cpi_lagos_all", "2024-11-01")] == pytest.approx(150.0)
    assert by_id[("nbs_cpi_lagos_food", "2025-09-01")] == pytest.approx(142.0)
    # the stray 2025-10-03 date cell normalizes to day 01, not day 03
    assert by_id[("nbs_cpi_lagos_food", "2025-10-01")] == pytest.approx(145.0)
    assert ("nbs_cpi_lagos_food", "2025-10-03") not in by_id
    # "Nassarawa" (alternate spelling) maps to the same id as "Nasarawa"
    assert by_id[("nbs_cpi_nasarawa_food", "2024-11-01")] == pytest.approx(100.0)
    # an unmapped state name is skipped, not raised
    assert not any("atlantis" in iid for iid, _ in by_id)


def test_nbs_cpi_state_connector_old_era_layout(monkeypatch):
    """Old-era files (pre-rebase): title shifted 6 rows down, header split
    across two rows ("Food"/"All" then "Items" on the next row). Same
    column positions as the new era -- only the row offset differs."""
    from collectors import nbs_cpi_state as nbs

    xlsx_bytes = _make_cpi_workbook(title_row=7, old_era_header=True)
    resources = {"resources": [
        {"title": "November 2024 CPI Tables", "filename": "cpi_1NewNov_2024.xlsx", "url": "http://x/cpi.xlsx"},
    ]}

    def fake_get(url, timeout=90.0):
        if url == nbs.RESOURCES_URL:
            import json
            return json.dumps(resources).encode()
        return xlsx_bytes

    monkeypatch.setattr(nbs, "_get", fake_get)
    rows = list(nbs.NBSCPIStateConnector().fetch())

    by_id = {(r["indicator_id"], r["obs_date"]): r["value"] for r in rows}
    assert by_id[("nbs_cpi_lagos_food", "2025-10-01")] == pytest.approx(145.0)
    assert by_id[("nbs_cpi_lagos_all", "2025-10-01")] == pytest.approx(155.0)


def test_nbs_cpi_state_connector_extracts_xlsx_from_zip_and_skips_pdf(monkeypatch):
    """Jul 2025+ resources bundle a .pdf (narrative report) and a .xlsx
    (the data) inside one .zip. The .pdf-only resource has no data at all
    and must be skipped rather than attempted."""
    import io
    import json
    import zipfile

    from collectors import nbs_cpi_state as nbs

    xlsx_bytes = _make_cpi_workbook(title_row=1, old_era_header=False)
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as z:
        z.writestr("CPI_OCTOBER_2025.pdf", b"%PDF-fake")
        z.writestr("cpi_1New_October2025.xlsx", xlsx_bytes)

    resources = {"resources": [
        {"title": "October 2025 CPI Report", "filename": "CPI_OCTOBER_2025.zip", "url": "http://x/zip"},
        {"title": "October 2025 CPI Report", "filename": "CPI_OCTOBER_2025.pdf", "url": "http://x/pdf"},
    ]}

    def fake_get(url, timeout=90.0):
        if url == nbs.RESOURCES_URL:
            return json.dumps(resources).encode()
        if url == "http://x/zip":
            return zip_buf.getvalue()
        raise AssertionError(f"the .pdf-only resource must never be fetched, got {url}")

    monkeypatch.setattr(nbs, "_get", fake_get)
    rows = list(nbs.NBSCPIStateConnector().fetch())

    by_id = {(r["indicator_id"], r["obs_date"]): r["value"] for r in rows}
    assert by_id[("nbs_cpi_lagos_food", "2024-11-01")] == pytest.approx(140.0)


def test_nbs_cpi_state_connector_skips_unfetchable_resource_without_aborting(monkeypatch, capsys):
    """One resource that fails to download must not abort the whole run --
    the other, good, resource must still be yielded -- and (audit #90) the
    skip must be visible in the run's own output."""
    import json

    from collectors import nbs_cpi_state as nbs

    good_bytes = _make_cpi_workbook(title_row=1, old_era_header=False)
    resources = {"resources": [
        {"title": "September 2025 CPI Report", "filename": "bad.xlsx", "url": "http://x/bad"},
        {"title": "October 2025 CPI Report", "filename": "good.xlsx", "url": "http://x/good"},
    ]}

    def fake_get(url, timeout=90.0):
        if url == nbs.RESOURCES_URL:
            return json.dumps(resources).encode()
        if url == "http://x/bad":
            raise ConnectionError("simulated failure")
        if url == "http://x/good":
            return good_bytes
        raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr(nbs, "_get", fake_get)
    rows = list(nbs.NBSCPIStateConnector().fetch())

    by_id = {(r["indicator_id"], r["obs_date"]): r["value"] for r in rows}
    assert by_id[("nbs_cpi_lagos_food", "2024-11-01")] == pytest.approx(140.0)
    assert "skipped 1 of 2" in capsys.readouterr().out


def test_dmo_select_debt_figures_2014_variant():
    """2014's layout combines External+Domestic-FGN into an orphaned
    "Sub-Total" (no domestic/external keyword of its own) before a
    separate States-domestic line and the real Grand-Total -- domestic
    must be the SUM of both domestic-labeled lines, and the orphaned
    sub-total must not be mistaken for the grand total."""
    from collectors.dmo_public_debt import _labeled_rows, _select_debt_figures

    table = [
        ["A.", "External Debt Stock (FGN + States)", "9,377.11", "1,460,297.92"],
        [None, "Domestic Debt Stock (FGN Only)", "47,653.61", "7,421,097.30"],
        [None, "Sub-Total", "57,030.73", "8,881,395.22"],
        ["B.", "", "", ""],
        [None, "Domestic Debt of States*", "9,963.72", "1,551,650.13"],
        ["C.", "", "", ""],
        [None, "Grand-Total (A+B)", "66,994.45", "10,433,045.35"],
    ]
    rows = _labeled_rows(table)
    usd, ngn = _select_debt_figures(rows)
    assert usd == pytest.approx((9377.11, 57617.33, 66994.45))
    assert ngn == pytest.approx((1460297.92, 8972747.43, 10433045.35))


def test_dmo_select_debt_figures_2018_variant_no_double_count():
    """2018's "D. Sub-Total" line is ALREADY the summed domestic total --
    summing it together with the FGN-only and States-only lines it's
    itself derived from would double-count."""
    from collectors.dmo_public_debt import _labeled_rows, _select_debt_figures

    table = [
        ["A. External Debt (FGN +States + FCT )", "", "22,083.44", "", "", "6,750,907.61", ""],
        ["B. Domestic Debt (FGN Only)", "39,749.55", None, None, "12,151,437.66", None, None],
        ["C. Domestic Debt (States + FCT)", "", "", "", "", "", ""],
        [None, None, "11,374.95", None, None, "3,477,321.00", None],
        ["D. Sub-Total — Domestic Debt (FGN + States + FCT)", "51,124.50", None, None, "15,628,758.66", None, None],
        ["E. Total (A+D)", "", "", "", "", "", ""],
        [None, None, "73,207.94", None, None, "22,379,666.27", None],
    ]
    rows = _labeled_rows(table)
    usd, ngn = _select_debt_figures(rows)
    assert usd == pytest.approx((22083.44, 51124.50, 73207.94))
    assert ngn == pytest.approx((6750907.61, 15628758.66, 22379666.27))


def test_dmo_select_debt_figures_modern_variant_skips_fgn_states_sublines():
    """2022/2026's layout gives each total a % column and FGN-only/States
    sub-lines under it -- the sub-lines (no "external"/"domestic"/"total"
    keyword of their own) must be skipped, not summed into anything."""
    from collectors.dmo_public_debt import _labeled_rows, _select_debt_figures

    table = [
        ["", "Debt Category", "Amount Outstanding\n(US$'M)", "Amount Outstanding\n(N'M)", "% of Total"],
        ["A.", "Total External Debt", "54,523.57", "75,198,046.27", "45.09%"],
        ["", "FGN Only", "47,690.77", "65,774,356.36", "39.44%"],
        ["", "States & FCT", "6,832.80", "9,423,689.91", "5.65%"],
        ["B.", "Total Domestic Debt", "66,409.14", "91,590,433.92", "54.91%"],
        ["", "FGN Only", "63,080.16", "86,999,153.24", "52.16%"],
        ["", "States & FCT", "3,328.98", "4,591,280.68", "2.75%"],
        ["C.", "Total Public Debt(A+B)", "120,932.71", "166,788,480.19", "100%"],
    ]
    rows = _labeled_rows(table)
    usd, ngn = _select_debt_figures(rows)
    assert usd == pytest.approx((54523.57, 66409.14, 120932.71))
    assert ngn == pytest.approx((75198046.27, 91590433.92, 166788480.19))


def test_dmo_select_debt_figures_handles_redundant_external_subline():
    """Some quarters (e.g. Sept 2025) print a redundant "External Debt"
    sub-line with no FGN/States split -- it repeats the same keyword as
    "A. Total External Debt" and must not be mistaken for a genuine
    second external figure."""
    from collectors.dmo_public_debt import _labeled_rows, _select_debt_figures

    table = [
        ["", "Debt Category", "Amount Outstanding\n(US$'M)", "Amount Outstanding\n(N'M)", "% of Total"],
        ["A.", "Total External Debt", "48,462.93", "71,475,552.31", "46.63%"],
        ["", "External Debt", "48,462.93", "71,475,552.31", "46.63%"],
        ["B.", "Total Domestic Debt", "55,474.75", "81,816,930.05", "53.37%"],
        ["", "FGN Only", "52,760.64", "77,814,027.86", "50.76%"],
        ["", "States & FCT", "2,714.11", "4,002,902.19", "2.61%"],
        ["C.", "Total Public Debt(A+B)", "103,937.68", "153,292,482.36", "100%"],
    ]
    rows = _labeled_rows(table)
    usd, ngn = _select_debt_figures(rows)
    assert usd == pytest.approx((48462.93, 55474.75, 103937.68))
    assert ngn == pytest.approx((71475552.31, 81816930.05, 153292482.36))


def test_dmo_select_debt_figures_drops_when_identity_fails():
    """A document whose external+domestic doesn't reconcile to its stated
    grand total must be dropped entirely, never guessed."""
    from collectors.dmo_public_debt import _select_debt_figures

    rows = [
        ("a. total external debt", 100.0, 1000.0),
        ("b. total domestic debt", 100.0, 1000.0),
        ("c. total public debt(a+b)", 999.0, 9999.0),  # doesn't reconcile
    ]
    assert _select_debt_figures(rows) is None


def test_dmo_parse_date_handles_multiple_formats():
    from collectors.dmo_public_debt import _parse_date

    assert _parse_date("NIGERIA'S TOTAL PUBLIC DEBT AS AT JUNE 30, 2026") == "2026-06-30"
    assert _parse_date("Nigeria's Public Debt Stock as at 31st March, 2015") == "2015-03-31"
    assert _parse_date("no date in here at all") is None


def test_dmo_iter_resources_pagination_stops_when_no_new_links(monkeypatch):
    from collectors import dmo_public_debt as dmo

    pages = {
        0: b'<a href="/20-q1">x</a><a href="/19-q0">x</a>',
        20: b'<a href="/19-q0">x</a>',  # no new links -- pagination must stop
    }

    def fake_get(url, referer, **kwargs):
        limitstart = int(url.rsplit("=", 1)[1])
        return pages[limitstart]

    monkeypatch.setattr(dmo, "_get", fake_get)
    resources = list(dmo._iter_resources())
    assert resources == [("20", "q1"), ("19", "q0")]


def test_dmo_connector_skips_unparseable_resource_without_aborting(monkeypatch, capsys):
    """One bad/unparseable quarterly document must not abort the whole
    run -- the other, good, documents must still be yielded -- and (audit
    #90) the skip must be visible in the run's own output."""
    from collectors import dmo_public_debt as dmo

    def fake_iter_resources():
        yield "1", "bad-doc"
        yield "2", "good-doc"

    def fake_get(url, referer, **kwargs):
        if "1-bad-doc" in url:
            raise ConnectionError("simulated failure")
        return b"good-doc-bytes"

    def fake_parse(raw):
        if raw == b"good-doc-bytes":
            return "2026-06-30", ((1.0, 2.0, 3.0), (10.0, 20.0, 30.0))
        raise AssertionError("should never be called for the bad doc")

    monkeypatch.setattr(dmo, "_iter_resources", fake_iter_resources)
    monkeypatch.setattr(dmo, "_get", fake_get)
    monkeypatch.setattr(dmo, "_parse_debt_document", fake_parse)

    rows = list(dmo.DMOPublicDebtConnector().fetch())
    assert len(rows) == 6
    assert {r["indicator_id"] for r in rows} == {
        "dmo_total_external_debt_usd", "dmo_total_domestic_debt_usd", "dmo_total_public_debt_usd",
        "dmo_total_external_debt_ngn", "dmo_total_domestic_debt_ngn", "dmo_total_public_debt_ngn",
    }
    assert "skipped 1 of 2" in capsys.readouterr().out


def _make_nibor_workbook(date_header="DATE", rows=None):
    """Builds a minimal NIBOR workbook matching FMDQ's confirmed layout
    (Tenor / Rate (%) / Change (%) / date column, header name drifted
    from "Updated Time" in 2022 to "DATE" now)."""
    import datetime
    import io

    import openpyxl

    rows = rows if rows is not None else [
        ("O/N", 20.2083, -0.0417, datetime.datetime(2026, 11, 24, 14, 0)),
        ("1M", 20.175, -0.1107, datetime.datetime(2026, 11, 24, 14, 0)),
        ("3M", 20.2917, -0.0583, datetime.datetime(2026, 11, 24, 14, 0)),
        ("6M", 20.4083, 0.0297, datetime.datetime(2026, 11, 24, 14, 0)),
    ]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Tenor", "Rate (%)", "Change (%)", date_header, "."])
    for row in rows:
        ws.append(list(row) + ["<i></i>"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_fmdq_nibor_parses_both_header_eras_and_drops_time_of_day():
    """Header text drifted from "Updated Time" (2022) to "DATE" (2026) --
    both must parse, and a time-of-day component on the date cell must be
    dropped (the date, not the timestamp, is what's stored)."""
    from collectors.fmdq_nibor import _parse_nibor_file

    for header in ("DATE", "Updated Time"):
        raw = _make_nibor_workbook(date_header=header)
        rows = list(_parse_nibor_file(raw))
        assert rows == [
            ("O/N", "2026-11-24", 20.2083),
            ("1M", "2026-11-24", 20.175),
            ("3M", "2026-11-24", 20.2917),
            ("6M", "2026-11-24", 20.4083),
        ]


def test_fmdq_nibor_connector_skips_unrecognized_tenor(monkeypatch):
    """A tenor label outside the known panel (O/N, 1M, 3M, 6M) must be
    skipped, never guessed at."""
    import datetime

    from collectors import fmdq_nibor as fmdq

    raw = _make_nibor_workbook(rows=[
        ("O/N", 20.0, 0.0, datetime.datetime(2026, 11, 24)),
        ("9M", 21.0, 0.0, datetime.datetime(2026, 11, 24)),  # not in TENOR_MAP
    ])

    monkeypatch.setattr(fmdq, "_iter_resources", lambda lookback_days: iter(["http://x/file.xlsx"]))
    monkeypatch.setattr(fmdq, "_get", lambda url, **kwargs: raw)

    rows = list(fmdq.FMDQNIBORConnector().fetch())
    assert len(rows) == 1
    assert rows[0]["indicator_id"] == "fmdq_nibor_on"


def test_fmdq_iter_resources_stops_at_lookback_window(monkeypatch):
    """Pagination must stop once a page's attachments are entirely older
    than the lookback window, and must NOT stop when lookback_days=None
    (the full-history backfill)."""
    import datetime
    import json

    from collectors import fmdq_nibor as fmdq

    today = datetime.date.today()
    pages = {
        1: [
            {"source_url": "http://x/p1a.xlsx", "date": today.isoformat()},
            {"source_url": "http://x/p1b.xlsx", "date": (today - datetime.timedelta(days=1)).isoformat()},
        ],
        2: [
            {"source_url": "http://x/p2a.xlsx", "date": (today - datetime.timedelta(days=30)).isoformat()},
        ],
        3: [],
    }

    def fake_get(url, **kwargs):
        page = int(url.rsplit("page=", 1)[1])
        return json.dumps(pages.get(page, [])).encode()

    monkeypatch.setattr(fmdq, "_get", fake_get)

    bounded = list(fmdq._iter_resources(lookback_days=14))
    assert bounded == ["http://x/p1a.xlsx", "http://x/p1b.xlsx"]  # stops before page 2

    unbounded = list(fmdq._iter_resources(lookback_days=None))
    assert unbounded == ["http://x/p1a.xlsx", "http://x/p1b.xlsx", "http://x/p2a.xlsx"]  # goes through page 2, stops on empty page 3


def test_fmdq_nibor_connector_skips_unparseable_file_without_aborting(monkeypatch, capsys):
    """One bad/unparseable daily file must not abort the whole run, and
    (audit #90) the skip must be visible in the run's own output -- the old
    bare except/continue gave no signal that anything was skipped at all."""
    from collectors import fmdq_nibor as fmdq

    def fake_iter_resources(lookback_days):
        yield "http://x/bad.xlsx"
        yield "http://x/good.xlsx"

    def fake_get(url, **kwargs):
        if "bad" in url:
            raise ConnectionError("simulated failure")
        return b"good-bytes"

    def fake_parse(raw):
        if raw == b"good-bytes":
            return iter([("O/N", "2026-11-24", 20.0)])
        raise AssertionError("should never be called for the bad file")

    monkeypatch.setattr(fmdq, "_iter_resources", fake_iter_resources)
    monkeypatch.setattr(fmdq, "_get", fake_get)
    monkeypatch.setattr(fmdq, "_parse_nibor_file", fake_parse)

    rows = list(fmdq.FMDQNIBORConnector().fetch())
    assert len(rows) == 1
    assert rows[0]["indicator_id"] == "fmdq_nibor_on"
    assert "skipped 1 of 2" in capsys.readouterr().out


def _make_sec_mmf_workbook(title, column_order, section_rows):
    """Builds a minimal SEC "Monthly Update on Registered Mutual Funds"
    workbook. column_order is a list of header strings in whatever order
    that era used (confirmed live: 2022 is S/N, FUND MANAGER, FUND, ...,
    "Return on Equity (RoE)"; 2026 is S/N, FUND, FUND MANAGER, ...,
    "RETURN ON EQUITY (ROE)" -- different order AND casing). section_rows
    is a list of either ("SECTION NAME",) for a section/sub-total header
    row, or a dict of {header_text: value} for a fund data row."""
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([title])
    ws.append(column_order)
    sn = 1
    for item in section_rows:
        if len(item) == 1:
            ws.append([item[0]])
        else:
            row = [None] * len(column_order)
            row[column_order.index("S/N")] = sn
            sn += 1
            for key, value in item.items():
                row[column_order.index(key)] = value
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_sec_mmf_parses_both_column_order_eras_and_only_the_money_market_section():
    """2022's column order (S/N, FUND MANAGER, FUND, ..., "Return on
    Equity (RoE)") and 2026's (S/N, FUND, FUND MANAGER, ...,
    "RETURN ON EQUITY (ROE)") must both parse by header *name*, never a
    hardcoded position -- and rows under "EQUITY BASED FUNDS" or past the
    money-market section's own "Sub Total" must never leak in."""
    from collectors.sec_money_market_funds import _parse_money_market_section

    for title, columns, roe_header in (
        ("SPREADSHEET OF REGISTERED MUTUAL FUNDS AS AT 31ST JANUARY, 2022",
         ["S/N", "FUND MANAGER", "FUND", "Return on Equity (RoE)"], "Return on Equity (RoE)"),
        ("MONTHLY UPDATE ON REGISTERED MUTUAL FUNDS AS AT 30TH SEPTEMBER, 2026",
         ["S/N", "FUND", "FUND MANAGER", "RETURN ON EQUITY (ROE)"], "RETURN ON EQUITY (ROE)"),
    ):
        raw = _make_sec_mmf_workbook(title, columns, [
            ("EQUITY BASED FUNDS",),
            {"FUND": "Some Equity Fund", "FUND MANAGER": "X", roe_header: 0.5},
            ("Sub Total",),
            ("MONEY MARKET FUNDS",),
            {"FUND": "AIICO Money Market Fund", "FUND MANAGER": "AIICO", roe_header: 0.0153},
            {"FUND": "ARM Money Market Fund", "FUND MANAGER": "ARM", roe_header: 0.0102},
            ("Sub Total",),
            ("BOND/FIXED INCOME FUNDS",),
            {"FUND": "Some Bond Fund", "FUND MANAGER": "Y", roe_header: 0.2},
        ])
        rows = list(_parse_money_market_section(raw))
        assert rows == [
            ("AIICO Money Market Fund", 0.0153, 2022 if "2022" in title else 2026, 1 if "2022" in title else 9),
            ("ARM Money Market Fund", 0.0102, 2022 if "2022" in title else 2026, 1 if "2022" in title else 9),
        ]


def test_sec_mmf_skips_div0_without_crashing():
    """A fund's ROE cell is occasionally a literal "#DIV/0!" string (a
    newly-registered fund with zero prior-month NAV, confirmed live in the
    Sept 2026 file) -- must be skipped, never coerced to 0 or guessed."""
    from collectors.sec_money_market_funds import _parse_money_market_section

    columns = ["S/N", "FUND", "FUND MANAGER", "RETURN ON EQUITY (ROE)"]
    raw = _make_sec_mmf_workbook(
        "MONTHLY UPDATE ON REGISTERED MUTUAL FUNDS AS AT 30TH SEPTEMBER, 2026",
        columns,
        [
            ("MONEY MARKET FUNDS",),
            {"FUND": "Broken Fund", "FUND MANAGER": "Z", "RETURN ON EQUITY (ROE)": "#DIV/0!"},
            {"FUND": "AIICO Money Market Fund", "FUND MANAGER": "AIICO", "RETURN ON EQUITY (ROE)": 0.0153},
        ],
    )
    rows = list(_parse_money_market_section(raw))
    assert rows == [("AIICO Money Market Fund", 0.0153, 2026, 9)]


def test_sec_mmf_connector_yields_percent_scaled_value_with_month_end_date(monkeypatch):
    """The ROE column is a fraction (0.0138 = 1.38%) -- the connector must
    scale by 100 to match the project's own Percent (%) convention (mpr/
    inflation store e.g. 23.0000 for 23%, confirmed live), and obs_date
    must be the report month's last calendar day, not the 1st or the
    literal day digit in the title text."""
    from collectors import sec_money_market_funds as sec

    raw = _make_sec_mmf_workbook(
        "MONTHLY UPDATE ON REGISTERED MUTUAL FUNDS AS AT 30TH SEPTEMBER, 2026",
        ["S/N", "FUND", "FUND MANAGER", "RETURN ON EQUITY (ROE)"],
        [
            ("MONEY MARKET FUNDS",),
            {"FUND": "AIICO Money Market Fund", "FUND MANAGER": "AIICO", "RETURN ON EQUITY (ROE)": 0.0153},
        ],
    )
    monkeypatch.setattr(sec, "_iter_resources", lambda start_year: iter(["http://x/file.xlsx"]))
    monkeypatch.setattr(sec, "_get", lambda url, **kwargs: raw)

    rows = list(sec.SECMoneyMarketFundConnector().fetch())
    assert rows == [{
        "indicator_id": "secmmf_aiico_money_market_fund",
        "obs_date": "2026-09-30",
        "value": pytest.approx(1.53),
        "source": "SEC",
    }]


def test_sec_mmf_connector_skips_unparseable_file_without_aborting(capsys, monkeypatch):
    """One bad/unparseable monthly file (e.g. the site retitling the sheet)
    must not abort the whole run, and (audit #90 pattern) the skip must be
    visible in the run's own output."""
    from collectors import sec_money_market_funds as sec

    def fake_iter_resources(start_year):
        yield "http://x/bad.xlsx"
        yield "http://x/good.xlsx"

    good_raw = _make_sec_mmf_workbook(
        "MONTHLY UPDATE ON REGISTERED MUTUAL FUNDS AS AT 30TH SEPTEMBER, 2026",
        ["S/N", "FUND", "FUND MANAGER", "RETURN ON EQUITY (ROE)"],
        [("MONEY MARKET FUNDS",), {"FUND": "AIICO Money Market Fund", "FUND MANAGER": "AIICO", "RETURN ON EQUITY (ROE)": 0.0153}],
    )

    def fake_get(url, **kwargs):
        if "bad" in url:
            raise ConnectionError("simulated failure")
        return good_raw

    monkeypatch.setattr(sec, "_iter_resources", fake_iter_resources)
    monkeypatch.setattr(sec, "_get", fake_get)

    rows = list(sec.SECMoneyMarketFundConnector().fetch())
    assert len(rows) == 1
    assert rows[0]["indicator_id"] == "secmmf_aiico_money_market_fund"
    assert "skipped 1 of 2" in capsys.readouterr().out


def test_budget_office_select_revenue_and_deficit_2018_labels():
    """2018's row labels ("TOTAL RETAINED REVENUE", "Fiscal Deficit") are
    different text from 2026's, but the "A" / "deficit" selection rules
    must still find them, and column 6 must still be the actual value."""
    from collectors.budget_office import _select_revenue_and_deficit

    rows = [
        ["S/No", "Item", "BUDGET", None, None, "ACTUAL", None, "VARIANCE", None],
        ["A", "TOTAL RETAINED REVENUE", "5,084.40", "7,165.87", "1,791.47", "974.51", "806.64", "(984.83)", "(54.97)"],
        ["17", "Total Recurrent Expenditure 2018", "4,832.27", "5,720.31", "1,430.08", "877.14", "1,298.67", "(131.41)", "(9.19)"],
        ["28", "Fiscal Deficit", "(2,356.78)", "(1,954.47)", "(488.61)", "(71.65)", "( 593.17)", "(104.55)", "2 1.40"],
    ]
    revenue, deficit = _select_revenue_and_deficit(rows)
    assert revenue == pytest.approx(806.64)
    assert deficit == pytest.approx(-593.17)


def test_budget_office_select_revenue_and_deficit_2026_labels():
    """2026's labels ("AGGREGATE FEDERAL GOVERNMENT REVENUE", "Aggregate
    Fiscal Deficit") differ from 2018's, and the deficit value uses a
    leading minus sign instead of parens -- both conventions must parse."""
    from collectors.budget_office import _select_revenue_and_deficit

    rows = [
        ["S/No", "ITEMS", "BUDGET", None, None, "ACTUAL", None, None, None],
        ["A", "AGGREGATE FEDERAL GOVERNMENT REVENUE", "40,889.76", "36,866.68", "9,216.67", "4,954.33", "5,075.43", "-4,141.24", "(44.93)"],
        ["33", "Aggregate Fiscal Deficit", "-7,426.48", "-31,456.63", "-7,864.16", "-3,769.59", "-4,686.82", "-3,177.34", "40.40"],
    ]
    revenue, deficit = _select_revenue_and_deficit(rows)
    assert revenue == pytest.approx(5075.43)
    assert deficit == pytest.approx(-4686.82)


def test_budget_office_find_table_page_skips_table_of_contents():
    """The "LIST OF TABLES" table-of-contents page also mentions "Table
    3.9" and "expenditure and fiscal" in its entry title -- the real
    table page (the one with an actual extractable table) must win, not
    whichever page the text search hits first."""
    from collectors.budget_office import _find_table_page

    class FakePage:
        def __init__(self, text, tables):
            self._text = text
            self._tables = tables

        def extract_text(self):
            return self._text

        def extract_tables(self):
            return self._tables

    class FakePDF:
        pages = [
            FakePage("LIST OF TABLES\nTable 3.9: FGN Budget Expenditure and Fiscal Account ... 48", []),
            FakePage("Table 3.9: FGN Budget Expenditure and Fiscal Account as at March 2026", [[["A", "REVENUE"]]]),
        ]

    page, text = _find_table_page(FakePDF())
    assert page is FakePDF.pages[1]
    assert "as at March 2026" in text


def test_budget_office_get_raises_on_truncated_download(monkeypatch):
    """Confirmed on the live server: a download can report HTTP 200
    success while silently delivering fewer bytes than its own declared
    Content-Disposition size= -- this must be treated as a failure to
    retry, not a silent success."""
    import urllib.request

    from collectors import budget_office as bo

    class FakeResponse:
        headers = {"Content-Disposition": 'attachment; filename="x.pdf"; size=100'}

        def read(self):
            return b"short"  # far fewer than the declared 100 bytes

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: FakeResponse())
    with pytest.raises(ValueError, match="truncated"):
        bo._get_once("http://x/file.pdf", timeout=10.0)


def test_budget_office_get_abandons_stuck_fetch_instead_of_hanging(monkeypatch):
    """Confirmed live: a slow-trickling download can block forever inside
    a single urlopen read call (the per-read timeout never fires), and a
    ThreadPoolExecutor's "with" block re-blocks on shutdown(wait=True) for
    that stuck thread even after future.result(timeout=...) gives up --
    reproduced as a real ~45-minute hang on one document. _get must
    actually return control (and eventually raise, after exhausting
    retries) within a bounded time, not hang for however long the stuck
    fetch takes."""
    import time as time_module

    from collectors import budget_office as bo

    def never_returns(url, timeout):
        time_module.sleep(timeout * 10)  # far longer than _get will wait
        return b"too-late"

    monkeypatch.setattr(bo, "_get_once", never_returns)

    start = time_module.monotonic()
    with pytest.raises(TimeoutError, match="abandoning"):
        bo._get("http://x/slow.pdf", timeout=0.2, attempts=2, backoff=0)
    elapsed = time_module.monotonic() - start
    assert elapsed < 5, f"_get should abandon a stuck fetch quickly, took {elapsed:.1f}s"


def test_budget_office_iter_resources_skips_years_before_table_3_9_format(monkeypatch):
    """Confirmed on the live site: the 2009 report has no "Table 3.9" at
    all -- it uses an unrelated "Table 3" about oil production, from
    before the Budget Office adopted this report template. Fetching those
    years is guaranteed-wasted work against a confirmed slow/flaky server,
    every single collection run, so start_year must actually filter them
    out rather than just being an unused parameter."""
    from collectors import budget_office as bo

    category_html = """
    <a href="/index.php/resources/internal-resources/reports/quarterly-budget-implementation/2009-first-quarter-budget-implementation-report">2009</a>
    <a href="/index.php/resources/internal-resources/reports/quarterly-budget-implementation/2018-first-quarter-budget-implementation-report">2018</a>
    """
    year_pages = {
        "https://budgetoffice.gov.ng/index.php/resources/internal-resources/reports/quarterly-budget-implementation/2009-first-quarter-budget-implementation-report":
            '<a href="/index.php/2009q1/download">x</a>',
        "https://budgetoffice.gov.ng/index.php/resources/internal-resources/reports/quarterly-budget-implementation/2018-first-quarter-budget-implementation-report":
            '<a href="/index.php/2018q1/download">x</a>',
    }

    def fake_get(url, **kwargs):
        if url == bo.CATEGORY_URL:
            return category_html.encode()
        return year_pages[url].encode()

    monkeypatch.setattr(bo, "_get", fake_get)

    urls = list(bo._iter_resources(start_year=2015))
    assert urls == ["https://budgetoffice.gov.ng/index.php/2018q1/download"]


def test_budget_office_connector_skips_unparseable_document_without_aborting(monkeypatch, capsys):
    """One bad/unparseable/truncated document must not abort the whole
    run -- the other, good, documents must still be yielded -- and (audit
    #90) the skip must be visible in the run's own output."""
    from collectors import budget_office as bo

    def fake_iter_resources(start_year=2015):
        yield "http://x/bad.pdf"
        yield "http://x/good.pdf"

    def fake_get(url, **kwargs):
        if "bad" in url:
            raise ConnectionError("simulated failure")
        return b"good-bytes"

    def fake_parse(raw):
        if raw == b"good-bytes":
            return "2026-03-31", 5075.43, -4686.82
        raise AssertionError("should never be called for the bad document")

    monkeypatch.setattr(bo, "_iter_resources", fake_iter_resources)
    monkeypatch.setattr(bo, "_get", fake_get)
    monkeypatch.setattr(bo, "_parse_bir_document", fake_parse)

    rows = list(bo.BudgetOfficeConnector().fetch())
    assert len(rows) == 2
    assert {r["indicator_id"] for r in rows} == {"budgetoffice_revenue_actual", "budgetoffice_fiscal_deficit_actual"}
    assert "skipped 1 of 2" in capsys.readouterr().out


# ── CBN MPC communique connector (audit #82) ──
# Decision-clause text below is copied verbatim from the actual, live
# communique PDFs confirmed on cbn.gov.ng (Nov 2026 No.165/308th meeting,
# Feb 2024 No.150/293rd meeting, Jul 2022 No.143) -- not invented text.

_MPC_165_TEXT = """MONETARY POLICY COMMUNIQUE NO.165
Central Bank of Nigeria
Date: Tuesday, 24th November 2026
Ref: CBN/MPC/COM/165/308
MONETARY POLICY RATE RETAINED AT 23.00 PER CENT
Decisions of the MPC
The Committee decided as follows:
1. Retain the Monetary Policy Rate at 23.0 per cent.
2. Retain the Standing Facilities Corridor at +50/-300 basis points around the MPR."""

_MPC_150_TEXT = """MONETARY POLICY COMMUNIQUE NO.150
Central Bank of Nigeria
Date: Tuesday, 27 February 2024
Ref: CBN/MPC/COM/150/293
MONETARY POLICY RATE INCREASED BY 400 BASIS POINTS TO 22.75 PERCENT.
Decisions of the MPC
The Committee decided to further tighten monetary policy as follows:
1. Raise the MPR by 400 basis points to 22.75 from 18.75 per cent.
2. Adjust the asymmetric corridor around the MPR to +100/-700 from +100/-300 basis points."""

_MPC_143_TEXT = """CENTRAL BANK OF NIGERIA COMMUNIQUE NO. 143 OF THE MONETARY POLICY
COMMITTEE MEETING HELD ON MONDAY 18th AND TUESDAY 19th July 2022
The Committee thus voted unanimously to raise the Monetary Policy Rate
(MPR). One member voted to increase the MPR by 150 basis points, six members
by 100 basis points, one member by 75 basis points and three members by 50
basis points. Consequently, the Committee resolved to increase the MPR by 100
basis points from 13.0 per cent to 14.0 per cent.
In summary, the MPC voted to:
I. Increase the MPR from 13.0 to 14.0 per cent;
II. Retain the asymmetric corridor at +100/-700 basis points around the MPR;"""


def test_mpc_extract_mpr_value_retain_phrasing():
    from collectors.cbn_mpc_communique import _extract_mpr_value
    assert _extract_mpr_value(_MPC_165_TEXT) == 23.0


def test_mpc_extract_mpr_value_handles_to_x_from_y_trap():
    """'Raise the MPR by 400 basis points to 22.75 from 18.75 per cent' --
    the number directly before 'per cent' is 18.75, the OLD rate. Naively
    grabbing it would silently store the superseded rate as the decision."""
    from collectors.cbn_mpc_communique import _extract_mpr_value
    assert _extract_mpr_value(_MPC_150_TEXT) == 22.75


def test_mpc_extract_mpr_value_older_prose_format():
    from collectors.cbn_mpc_communique import _extract_mpr_value
    assert _extract_mpr_value(_MPC_143_TEXT) == 14.0


def test_mpc_extract_mpr_value_none_when_no_decision_found():
    from collectors.cbn_mpc_communique import _extract_mpr_value
    assert _extract_mpr_value("No decision text here at all.") is None


_MPC_142_TEXT = """Central Bank of Nigeria Communique No. 142
Date: Tuesday, 24th May 2022
Having carefully reviewed the developments of the last two months and the
outlook for both the domestic and global economies, as well as the benefits
and downsides of each policy option, the Committee decided to raise the
Monetary Policy Rate (MPR) to rein in the current rise in inflation as Members
were of the view that the continued uptrend would adversely affect growth.
The Bank further reaffirmed its commitment to continue to provide support to
priority sectors as the need arises to support growth until the current upward
pressure in price development abates.
The Committee thus decided by unanimous vote to raise the Monetary Policy
Rate (MPR). Six (6) members voted to raise the MPR by 150 basis points, four (4)
members by 100 basis points, and One (1) member by 50 basis points.
In summary, the MPC voted to:
I. Raise the MPR to 13.0 per cent;
II. Retain the asymmetric corridor of +100/-700 basis points around the MPR;
III. Retain the CRR at 27.5 per cent; and
IV. Retain the Liquidity Ratio at 30 per cent."""


def test_mpc_extract_mpr_value_reaches_itemized_clause_past_intro_sentence():
    """Found live on No.142 (24 May 2022): the body opens with an intro
    sentence ("...decided to raise the Monetary Policy Rate (MPR) to rein
    in...") with no number in it at all, and the real decision only shows
    up ~250 chars later in the itemized list ("I. Raise the MPR to 13.0 per
    cent"). A too-short tail window cut off right before "per cent" and
    (since the match span swallows that text) finditer never got a second
    look at the itemized clause either, so the whole document was skipped
    as unparseable rather than silently guessing."""
    from collectors.cbn_mpc_communique import _extract_mpr_value
    assert _extract_mpr_value(_MPC_142_TEXT) == 13.0


def test_mpc_extract_mpr_value_reset_phrasing():
    """Found by running the connector live, not anticipated up front:
    No.164 (307th meeting, Sep 2026) used "Reset the Monetary Policy Rate
    at 23 per cent" for a one-off operational corridor recalibration."""
    from collectors.cbn_mpc_communique import _extract_mpr_value
    text = (
        "MONETARY POLICY COMMITTEE RESETS THE MONETARY POLICY RATE AT 23.00 PER CENT\n"
        "AND RECALIBRATES THE CORRIDOR\n"
        "Decisions of the MPC\n"
        "The Committee decided as follows:\n"
        "1. Reset the Monetary Policy Rate at 23 per cent.\n"
        "2. Recalibrate the Standing Facilities Corridor to +50/-300 basis points around the MPR."
    )
    assert _extract_mpr_value(text) == 23.0


def test_mpc_meeting_date_day_then_month_order():
    from collectors.cbn_mpc_communique import _meeting_date
    assert _meeting_date(
        "Communique No. 139 of the 282nd Meeting held on Monday 22nd and Tuesday 23nd November 2021"
    ) == date(2021, 11, 23)


def test_mpc_meeting_date_month_then_day_order():
    from collectors.cbn_mpc_communique import _meeting_date
    assert _meeting_date(
        "Communique No.139 of Monetary Policy Committee Meeting of November 22nd-23rd, 2021"
    ) == date(2021, 11, 23)


def test_mpc_meeting_date_single_day_meeting():
    from collectors.cbn_mpc_communique import _meeting_date
    assert _meeting_date(
        "Communique No.152 Of The Monetary Policy Committee Meeting Held Monday 21st May 2024."
    ) == date(2024, 5, 21)


def test_mpc_connector_skips_a_non_communique_entry_and_a_bad_pdf(monkeypatch, capsys):
    """A 'Personal Statements of Members' index entry (no decision text at
    all) must be filtered out by title before ever fetching its PDF, and a
    PDF that fails to download/parse must not abort the run -- consistent
    with every other PDF-based connector in this project."""
    from collectors import cbn_mpc_communique as mpc

    index = [
        {"title": "Personal Statements of Members for the 308th Meeting of the Monetary Policy Committee (MPC)",
         "link": "/Out/2026/CCD/statements.pdf"},
        {"title": "Central Bank of Nigeria Communique No.165 of the 308th Meeting of Monetary Policy Committee held on Tuesday, 24th November 2026",
         "link": "/Out/2026/CCD/bad.pdf"},
        {"title": "Central Bank of Nigeria Communique No.150 of the 293rd Meeting of Monetary Policy Committee held on Tuesday, 27th February 2024",
         "link": "/Out/2024/CCD/good.pdf"},
    ]
    monkeypatch.setattr(mpc, "_get_json", lambda url: index)

    def fake_get_pdf_text(url):
        if "bad" in url:
            raise ConnectionError("simulated failure")
        if "good" in url:
            return _MPC_150_TEXT
        raise AssertionError("the Personal Statements entry must never be fetched")

    monkeypatch.setattr(mpc, "_get_pdf_text", fake_get_pdf_text)

    rows = list(mpc.CBNMPCCommuniqueConnector().fetch(start_year=2020))
    assert len(rows) == 1
    assert rows[0] == {"indicator_id": "mpr", "obs_date": "2024-02-27", "value": 22.75, "source": "CBN"}
    assert "skipped 1 of 2" in capsys.readouterr().out


def test_mpc_connector_prefers_clean_communique_over_personal_statements_bundle(monkeypatch, capsys):
    """Confirmed live on No.144 (27 Sep 2022): once the clean 'GOVERNORS
    FINAL COMMUNIQUE' entry has already yielded a value for a date, the
    much longer 'and Personal Statement' bundle for that same meeting must
    never even be fetched -- it's full of individual members' own
    dissenting proposed rates and would otherwise just burn time hitting
    this project's confirmed-slow PDF server for a document whose value
    (if parsed at all) is always either redundant or disagreeing noise.
    The bundle entry is listed FIRST in the index here specifically to
    prove the clean-first ordering doesn't depend on index order."""
    from collectors import cbn_mpc_communique as mpc

    index = [
        {"title": "Communique No.144 of the Monetary Policy Committee held on Tuesday 27th September 2022 "
                  "and Personal Statement of Members",
         "link": "/Out/2022/CCD/bundle.pdf"},
        {"title": "Governors Final Communique No.144 of the Monetary Policy Committee held on "
                  "Tuesday 27th September 2022",
         "link": "/Out/2022/CCD/clean.pdf"},
    ]
    monkeypatch.setattr(mpc, "_get_json", lambda url: index)

    def fake_get_pdf_text(url):
        if "clean" in url:
            return "The Committee decided to raise the Monetary Policy Rate to 15.5 per cent."
        raise AssertionError("the bundle must never be fetched once the clean entry has a value")

    monkeypatch.setattr(mpc, "_get_pdf_text", fake_get_pdf_text)

    rows = list(mpc.CBNMPCCommuniqueConnector().fetch(start_year=2020))
    assert rows == [{"indicator_id": "mpr", "obs_date": "2022-09-27", "value": 15.5, "source": "CBN"}]
    assert capsys.readouterr().out == ""


def test_mpc_connector_falls_back_to_personal_statements_bundle_when_no_clean_entry_exists(monkeypatch):
    """Two real meetings in this range (2020-05-28, 2021-03-23) have no
    separate clean entry at all -- the 'with Personal Statements of
    Members' bundle is the only source for those, so it must still be
    tried, not unconditionally skipped by title."""
    from collectors import cbn_mpc_communique as mpc

    index = [
        {"title": "Central Bank of Nigeria Communique No 130 of the 273rd Monetary Policy Committee Meeting "
                  "held on May 28, 2020, with Personal Statements of Members",
         "link": "/Out/2020/MPD/bundle_only.pdf"},
    ]
    monkeypatch.setattr(mpc, "_get_json", lambda url: index)
    monkeypatch.setattr(
        mpc, "_get_pdf_text",
        lambda url: "The Committee decided to retain the Monetary Policy Rate at 12.5 per cent.",
    )

    rows = list(mpc.CBNMPCCommuniqueConnector().fetch(start_year=2020))
    assert rows == [{"indicator_id": "mpr", "obs_date": "2020-05-28", "value": 12.5, "source": "CBN"}]


def test_mpc_connector_filters_out_meetings_before_start_year(monkeypatch):
    from collectors import cbn_mpc_communique as mpc

    index = [
        {"title": "Central Bank of Nigeria Communique No. 128 of the 271st Monetary Policy Committee "
                  "Meeting held on Thursday 23rd and Friday 24th January, 2020",
         "link": "/Out/2020/old.pdf"},
    ]
    monkeypatch.setattr(mpc, "_get_json", lambda url: index)

    assert list(mpc._iter_communique_entries(start_year=2021)) == []
    assert list(mpc._iter_communique_entries(start_year=2020)) != []


def test_collector_runner_writes_demo_safe_snapshot(tmp_path):
    from collectors import runner
    from collectors.base import Connector

    class _Mock(Connector):
        name = "mock"
        source_label = "Mock"
        def fetch(self, start_year=2015):
            yield {"indicator_id": "wb_inflation", "obs_date": "2023-01-01", "value": 24.66, "source": "Mock"}

    summary = runner.run(connectors=[_Mock()], out_dir=str(tmp_path), write_db=False, stamp="unit")
    assert summary["rows"] == 1
    assert summary["written_to_db"] == 0  # never writes to DB by default
    assert (tmp_path / "collected_unit.json").exists()


def test_collector_runner_applies_unit_aware_range_checks(tmp_path):
    """Audit #31: validate_batch() was being called with no `units=`, so the
    per-unit plausible-range check (one of the three things the finding
    named -- range/jump/unit) never fired for any collector-run data, only
    the unitless scale/jump checks. 'inflation' is a real INDICATORS entry
    with unit 'Percent (%)' (plausible range roughly -100..1000); a value of
    50000 must be flagged once units are wired through."""
    from collectors import runner
    from collectors.base import Connector

    class _Mock(Connector):
        name = "mock"
        source_label = "Mock"
        def fetch(self, start_year=2015):
            yield {"indicator_id": "inflation", "obs_date": "2023-01-01", "value": 50000.0, "source": "Mock"}

    summary = runner.run(connectors=[_Mock()], out_dir=str(tmp_path), write_db=False, stamp="unitcheck")
    assert summary["flagged"] == 1


def test_upsert_raises_loudly_when_write_requested_but_service_key_missing(monkeypatch):
    """Regression for a real incident: a missing SUPABASE_SERVICE_KEY repo
    secret let the scheduled collector report "success" for ~2 weeks while
    silently writing zero rows, because _upsert() used to `return 0` on
    missing credentials with no exception and no log line. Once a write is
    actually requested (NPE_COLLECT_WRITE=true), a missing/invalid
    credential must raise, not silently no-op."""
    from collectors import runner

    monkeypatch.setenv("NPE_COLLECT_WRITE", "true")
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    rows = [{"indicator_id": "inflation", "obs_date": "2025-01-01", "value": 34.8, "source": "NBS"}]
    with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_KEY"):
        runner._upsert(rows)


def test_collector_runner_fails_the_job_when_a_requested_write_errors(tmp_path, monkeypatch, capsys):
    """main()'s CLI entry must exit non-zero (failing the GitHub Actions job,
    which GitHub emails the repo owner about by default) when --write was
    passed but every connector's write raised -- instead of exiting 0 and
    looking identical to an ordinary day with nothing new to write."""
    from collectors import runner
    from collectors.base import Connector

    class _Mock(Connector):
        name = "mock"
        def fetch(self, start_year=2015):
            yield {"indicator_id": "inflation", "obs_date": "2025-01-01", "value": 34.8, "source": "Mock"}

    monkeypatch.setenv("NPE_COLLECT_WRITE", "true")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.setattr(runner, "DEFAULT_CONNECTORS", [_Mock()])
    monkeypatch.setattr("sys.argv", ["collectors.runner", "--write", "--out", str(tmp_path)])
    with pytest.raises(SystemExit):
        runner.main()


def test_collector_runner_upsert_writes_vintage_before_observation(monkeypatch):
    """The Ledger's vintage-first ordering must hold in the automated
    collector path too, not just the API's manual ingestion path."""
    from collectors import runner

    monkeypatch.setenv("NPE_COLLECT_WRITE", "true")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "test-service-key")

    order = []

    class _Query:
        def __init__(self, name):
            self.name = name

        def select(self, *a, **k): return self
        def in_(self, *a, **k): return self
        def range(self, *a, **k): return self
        def insert(self, *a, **k): return self
        def upsert(self, *a, **k): return self

        def execute(self):
            class R:
                data = []
            return R()

    class _FakeClient:
        def table(self, name):
            order.append(name)
            return _Query(name)

    monkeypatch.setattr("supabase.create_client", lambda url, key: _FakeClient())

    rows = [{"indicator_id": "inflation", "obs_date": "2025-01-01", "value": 34.8, "source": "NBS"}]
    written = runner._upsert(rows)

    assert written == 1  # no existing row for this (id, date) -> new, written
    assert order == ["observations", "observation_vintages", "observations"]


def test_collector_runner_upsert_chunks_large_batches(monkeypatch):
    """A connector with more rows than the chunk size (e.g. the daily oil
    series, ~4,000 rows) must not be sent as one oversized request -- and the
    vintage-before-observations ordering must still hold within each chunk."""
    from collectors import runner

    monkeypatch.setenv("NPE_COLLECT_WRITE", "true")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "test-service-key")

    calls = []  # (table_name, batch_size) in call order

    class _Query:
        def __init__(self, name):
            self.name = name

        def select(self, *a, **k): return self
        def in_(self, *a, **k): return self
        def range(self, *a, **k): return self

        def insert(self, payload):
            calls.append((self.name, len(payload)))
            return self

        def upsert(self, payload, on_conflict=None):
            calls.append((self.name, len(payload)))
            return self

        def execute(self):
            class R:
                data = []
            return R()

    class _FakeClient:
        def table(self, name):
            return _Query(name)

    monkeypatch.setattr("supabase.create_client", lambda url, key: _FakeClient())

    rows = [{"indicator_id": "cbn_crude_oil_price_daily", "obs_date": f"2020-01-{(i % 28) + 1:02d}",
             "value": float(i), "source": "CBN"} for i in range(1200)]
    written = runner._upsert(rows)

    assert written == 1200
    # 1200 rows at chunk size 500 -> 3 chunks of 500, 500, 200
    assert calls == [
        ("observation_vintages", 500), ("observations", 500),
        ("observation_vintages", 500), ("observations", 500),
        ("observation_vintages", 200), ("observations", 200),
    ]


def test_collector_runner_upsert_skips_rows_whose_value_is_unchanged(monkeypatch):
    """Audit #29/#122: every connector re-fetches its full history on every
    run, so writing every row unconditionally reinserted full history into
    observation_vintages daily (>70k rows/day observed, >25M/year). Only
    rows whose value actually differs from what's already stored (or that
    are new) should reach vintages/observations."""
    from collectors import runner

    monkeypatch.setenv("NPE_COLLECT_WRITE", "true")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "test-service-key")

    writes = []

    class _Query:
        def __init__(self, name):
            self.name = name

        def select(self, *a, **k): return self
        def in_(self, *a, **k): return self
        def range(self, *a, **k): return self

        def insert(self, payload):
            writes.append((self.name, payload))
            return self

        def upsert(self, payload, on_conflict=None):
            writes.append((self.name, payload))
            return self

        def execute(self):
            class R:
                data = [
                    {"indicator_id": "inflation", "obs_date": "2025-01-01", "value": 34.8},
                    {"indicator_id": "inflation", "obs_date": "2025-02-01", "value": 15.4},
                ]
            return R()

    class _FakeClient:
        def table(self, name):
            return _Query(name)

    monkeypatch.setattr("supabase.create_client", lambda url, key: _FakeClient())

    rows = [
        {"indicator_id": "inflation", "obs_date": "2025-01-01", "value": 34.8, "source": "NBS"},  # unchanged
        {"indicator_id": "inflation", "obs_date": "2025-02-01", "value": 16.1, "source": "NBS"},  # revised
        {"indicator_id": "inflation", "obs_date": "2025-03-01", "value": 14.1, "source": "NBS"},  # new
    ]
    written = runner._upsert(rows)

    assert written == 2  # the unchanged 2025-01-01 row is skipped entirely
    written_dates = {r["obs_date"] for _, payload in writes for r in payload}
    assert written_dates == {"2025-02-01", "2025-03-01"}


def test_value_changed_ignores_float_noise_past_the_column_precision():
    """Regression for #108: a value round-tripping through a connector's
    own parsing (an xlsx cell, a computed float) typically isn't the exact
    same binary float as the already-rounded value PostgREST returns --
    confirmed live, this was still writing fresh, functionally identical
    vintage rows for ~98% of "changed" writes even after the #29/#122
    incremental-write guard landed, because the old comparison was a raw
    `!=` with no awareness of the value column's NUMERIC(20,4) precision."""
    from collectors.runner import _value_changed

    assert _value_changed(143.0053, 143.00529999999998) is False  # same at 4dp
    assert _value_changed(143.0053, 143.0057) is True  # a real revision
    assert _value_changed(None, 143.0053) is True  # genuinely new row
    assert _value_changed("13.3190", 13.3192) is True  # real small revision, as strings too


def test_collector_runner_fetch_existing_values_paginates_past_1000_rows(monkeypatch):
    """PostgREST caps a single select at 1,000 rows by default. A connector
    with a longer history than that (e.g. the exchange-rate feed's ~5,000
    rows per currency) must have every existing row considered, not just
    the first page -- otherwise rows past the first page would look "new"
    every run and get rewritten/re-vintaged even when unchanged."""
    import datetime as _dt

    from collectors import runner

    base = _dt.date(2020, 1, 1)
    all_existing = [
        {"indicator_id": "x", "obs_date": (base + _dt.timedelta(days=i)).isoformat(), "value": float(i)}
        for i in range(1500)
    ]

    class _Query:
        def select(self, *a, **k): return self
        def in_(self, *a, **k): return self

        def range(self, start, end):
            self._start, self._end = start, end
            return self

        def execute(self):
            class R:
                pass
            r = R()
            r.data = all_existing[self._start:self._end + 1]
            return r

    class _FakeClient:
        def table(self, name):
            return _Query()

    existing = runner._fetch_existing_values(_FakeClient(), {"x"})
    assert len(existing) == 1500
    assert existing[("x", all_existing[1499]["obs_date"])] == 1499.0


def test_collector_runner_write_failure_in_one_connector_does_not_abort_others(tmp_path, monkeypatch):
    """Writing is per-connector: one connector's write raising (e.g. the known
    wb_gdp_usd numeric overflow) must not lose another connector's data for
    the same run -- this matters most for the unattended weekly cron."""
    from collectors import runner
    from collectors.base import Connector

    class _Good(Connector):
        name = "good"
        source_label = "Good"
        def fetch(self, start_year=2015):
            yield {"indicator_id": "wb_inflation", "obs_date": "2023-01-01", "value": 24.66, "source": "Mock"}

    class _Bad(Connector):
        name = "bad"
        source_label = "Bad"
        def fetch(self, start_year=2015):
            yield {"indicator_id": "wb_gdp_usd", "obs_date": "2023-01-01", "value": 1e20, "source": "Mock"}

    def fake_upsert(rows):
        if any(r["indicator_id"] == "wb_gdp_usd" for r in rows):
            raise RuntimeError("numeric field overflow")
        return len(rows)

    monkeypatch.setenv("NPE_COLLECT_WRITE", "true")
    monkeypatch.setattr(runner, "_upsert", fake_upsert)

    summary = runner.run(connectors=[_Good(), _Bad()], out_dir=str(tmp_path), write_db=True, stamp="unit2")

    assert summary["rows"] == 2  # both connectors' rows still land in the snapshot
    assert summary["written_to_db"] == 1  # only the good connector's row actually wrote
    assert "bad" in summary["write_errors"]
    assert "good" not in summary["write_errors"]


def test_collector_runner_survives_a_failing_connector(tmp_path):
    # regression: one connector raising must not abort the whole run
    from collectors import runner
    from collectors.base import Connector

    class _Boom(Connector):
        name = "boom"
        def fetch(self, start_year=2015):
            raise RuntimeError("connector exploded")

    class _Good(Connector):
        name = "good"
        def fetch(self, start_year=2015):
            yield {"indicator_id": "wb_gdp", "obs_date": "2023-01-01", "value": 1.0, "source": "Good"}

    summary = runner.run(connectors=[_Boom(), _Good()], out_dir=str(tmp_path), write_db=False, stamp="mix")
    assert summary["rows"] == 1                       # the good data survived
    assert "boom" in summary["errors"]                # the failure was recorded, not fatal


# --- Optional API-key auth + rate limiting middleware ---


def _client_stubbed(monkeypatch):
    monkeypatch.setattr(main, "fetch", lambda *a, **k: [{"obs_date": "2026-01-01", "value": 1.0}])
    main._rate_state.clear()
    return TestClient(main.app)


def test_api_open_by_default_no_auth(monkeypatch):
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    client = _client_stubbed(monkeypatch)
    # no key required: /ask reaches its 503 (disabled by default), not a 401
    assert client.post("/api/v1/ask", json={"question": "hello there"}).status_code == 503


def test_api_key_required_when_configured(monkeypatch):
    monkeypatch.setenv("NPE_API_KEYS", "k1,k2")
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    monkeypatch.setenv("NPE_ASK_ENABLED", "true")
    client = _client_stubbed(monkeypatch)
    assert client.post("/api/v1/ask", json={"question": "hello there"}).status_code == 401
    ok = client.post("/api/v1/ask", json={"question": "hello there"}, headers={"X-API-Key": "k1"})
    assert ok.status_code != 401  # passes auth (503 without an LLM key)


def test_rate_limit_returns_429(monkeypatch):
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "3")
    client = _client_stubbed(monkeypatch)
    codes = [client.get("/api/v1/coverage").status_code for _ in range(5)]
    assert 429 in codes
    assert codes[0] != 429  # first few allowed


def test_ask_has_its_own_much_stricter_rate_limit(monkeypatch):
    """/api/v1/ask calls a funded external API -- it must not share the
    generic 120/min read-only rate limit (that's no cost control at all
    for a pay-per-call endpoint). Give it a very high general limit but a
    tiny ask-specific one, and confirm the ask-specific one is what
    actually trips."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("NPE_ASK_ENABLED", "true")
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    monkeypatch.setenv("NPE_ASK_RATE_LIMIT_PER_MIN", "2")
    client = _client_stubbed(monkeypatch)
    codes = [client.post("/api/v1/ask", json={"question": f"q{i}?"}).status_code for i in range(5)]
    assert 429 in codes
    assert codes[0] == 503  # allowed through to the handler (then 503: no AI key) before the cap trips
    assert any("ask" in c.json().get("detail", "").lower() for c in
                [client.post("/api/v1/ask", json={"question": "another one"})])


def test_ask_caches_identical_questions_without_a_second_paid_call(monkeypatch):
    """Same question asked twice within the cache window must not call
    the paid Anthropic API a second time."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("NPE_ASK_ENABLED", "true")
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    monkeypatch.setenv("NPE_ASK_RATE_LIMIT_PER_MIN", "1000")
    main._CACHE.clear()
    calls = {"n": 0}

    def _fake_call_anthropic(*a, **k):
        calls["n"] += 1
        return {"text": "the answer", "model": "claude-sonnet-5", "usage": {}}

    monkeypatch.setattr(main.ai_assistant, "call_anthropic", _fake_call_anthropic)
    monkeypatch.setattr(main, "analytics_for", lambda *a, **k: {"data_points": 0})
    client = _client_stubbed(monkeypatch)

    first = client.post("/api/v1/ask", json={"question": "What is inflation?"})
    second = client.post("/api/v1/ask", json={"question": "  WHAT is   inflation?  "})
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == first.json()
    assert calls["n"] == 1  # second call served from cache, casefold/whitespace differences ignored
    main._CACHE.clear()


def test_sweep_rate_state_prunes_stale_entries(monkeypatch):
    """_rate_state used to only ever grow -- no eviction, no cap. A caller
    claiming a fresh IP every request (the old X-Forwarded-For spoofing
    vector, now closed separately) would have grown this dict without
    bound. Stale entries (older than 2x the rate window) must be pruned
    on the periodic sweep, regardless of how they got there."""
    main._rate_state.clear()
    monkeypatch.setattr(main, "_rate_last_sweep", 0.0)
    now = 10_000.0
    main._rate_state["stale-ip"] = (now - main._RATE_STALE_AFTER - 1, 5)
    main._rate_state["fresh-ip"] = (now - 1, 2)
    main._sweep_rate_state(now)
    assert "stale-ip" not in main._rate_state
    assert "fresh-ip" in main._rate_state


def test_sweep_rate_state_hard_cap_resets_table(monkeypatch):
    """If growth ever outpaces the periodic sweep (e.g. a burst within one
    sweep interval), the hard cap is a last-resort safety valve: a full
    reset is a brief false reset of everyone's count, not a memory leak."""
    main._rate_state.clear()
    monkeypatch.setattr(main, "_rate_last_sweep", 0.0)
    now = 10_000.0
    for i in range(main._RATE_STATE_MAX_ENTRIES + 1):
        main._rate_state[f"ip-{i}"] = (now, 1)
    main._sweep_rate_state(now)
    assert len(main._rate_state) == 0


def test_malformed_date_param_returns_422_not_500(monkeypatch):
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    client = _client_stubbed(monkeypatch)
    assert client.get("/api/v1/coverage?start=garbage").status_code == 422
    assert client.get("/api/v1/coverage?end=2020-13-45").status_code == 422
    assert client.get("/api/v1/coverage?start=2020-01-01").status_code == 200


def test_get_reads_carry_cache_headers(monkeypatch):
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    client = _client_stubbed(monkeypatch)
    r = client.get("/api/v1/coverage")
    assert "max-age" in r.headers.get("Cache-Control", "")


# --- HATEOAS / Richardson Maturity Model Level 3 ---

class _FakeRequest:
    """Minimal stand-in for fastapi.Request exposing base_url and headers,
    which is all hypermedia()/_base_url() read. Avoids spinning up a real
    server for unit tests. headers is a plain dict: Starlette's Headers
    and dict both support .get(key, default), so _base_url()'s
    request.headers.get("x-forwarded-proto", "") works against either."""
    def __init__(self, base="https://api.example.com/", headers=None):
        self.base_url = base
        self.headers = headers or {}


def test_hypermedia_always_includes_self_and_docs():
    links = main.hypermedia(_FakeRequest(), "/api/v1/summary")
    assert links["self"]["href"] == "https://api.example.com/api/v1/summary"
    assert links["index"]["href"] == "https://api.example.com/"
    assert links["docs"]["href"] == "https://api.example.com/docs"


def test_base_url_restores_https_from_the_forwarded_proto_header():
    """Render terminates TLS at its own edge and forwards over plain HTTP,
    so request.base_url shows http:// unless something restores https://.
    This now happens by reading X-Forwarded-Proto directly in _base_url()
    -- not via uvicorn's --forwarded-allow-ips (removed; see render.yaml),
    which also would have made request.client.host spoofable via
    X-Forwarded-For for the rate limiter."""
    req = _FakeRequest(base="http://api.example.com/", headers={"x-forwarded-proto": "https"})
    assert main._base_url(req) == "https://api.example.com"


def test_base_url_leaves_scheme_alone_without_the_header():
    """No X-Forwarded-Proto (e.g. local dev, or a client port scanning
    without going through Render's edge at all) -- base_url is used as-is,
    never forced to https behind the caller's back."""
    req = _FakeRequest(base="http://api.example.com/")
    assert main._base_url(req) == "http://api.example.com"


def test_hypermedia_root_omits_redundant_index():
    links = main.hypermedia(_FakeRequest(), "/")
    assert links["self"]["href"] == "https://api.example.com/"
    assert "index" not in links  # self already points at the root


def test_hypermedia_indicator_adds_analytics_and_export():
    links = main.hypermedia(_FakeRequest(), "/api/v1/gdp", indicator="gdp_growth")
    assert links["analytics"]["href"].endswith("/api/v1/analytics/gdp_growth")
    assert links["export_csv"]["href"].endswith("/api/v1/export/gdp_growth")


def test_inflation_endpoint_core_field_uses_nbs_definition_of_core(monkeypatch):
    """Audit #118: NBS's own CPI report headlines "all items less farm
    produce AND energy" as Core Inflation (verified live against the
    official Dec 2024 report: NBS states 29.28%, matching the
    inflation_core_energy indicator; inflation_core -- "less farm produce"
    only -- was a different, unlabelled 28.40% series). The "core" field
    must fetch inflation_core_energy, not inflation_core."""
    requested_ids = []

    def fake_fetch(indicator_id, start, end):
        requested_ids.append(indicator_id)
        return []

    monkeypatch.setattr(main, "fetch", fake_fetch)
    main.get_inflation(_FakeRequest(), start="2020-01-01", end=None)

    assert "inflation_core_energy" in requested_ids
    assert "inflation_core" not in requested_ids


def test_hypermedia_related_and_extra_links_resolve():
    links = main.hypermedia(
        _FakeRequest(), "/api/v1/analytics/inflation",
        related=["coverage"], extra={"export_csv": "/api/v1/export/inflation"},
    )
    assert links["coverage"]["href"].endswith(main.API_LINKS["coverage"])
    assert links["export_csv"]["href"].endswith("/api/v1/export/inflation")


def test_every_related_hypermedia_name_is_registered_in_api_links():
    """Regression: hypermedia()'s related-link lookup is a plain dict index
    (API_LINKS[name]), which raises KeyError -- a 500 -- for any name not
    registered there. /api/v1/gdp-real referenced "gdp_current_prices" in
    its related list before that key existed in API_LINKS, and no test
    caught it since nothing exercised the endpoint end-to-end. Statically
    scans main.py's source for every related=[...] literal and checks each
    name against API_LINKS, so a future endpoint can't ship the same bug."""
    import ast

    with open(main.__file__, encoding="utf-8") as f:
        tree = ast.parse(f.read())

    missing = []
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg == "related" and isinstance(node.value, ast.List):
            for elt in node.value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    if elt.value not in main.API_LINKS:
                        missing.append(elt.value)

    assert not missing, f"related=[...] names not registered in API_LINKS: {missing}"


# --- The Reconciler: concept divergence (main.py) ---

class _FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self._filter = None

    def select(self, *a, **k):
        return self

    def eq(self, field, value):
        self._filter = (field, value)
        return self

    def execute(self):
        class R:
            pass
        r = R()
        if self._filter:
            field, value = self._filter
            r.data = [row for row in self.rows if row.get(field) == value]
        else:
            r.data = list(self.rows)
        return r


class _FakeSupabase:
    def __init__(self, indicator_rows):
        self.indicator_rows = indicator_rows

    def table(self, name):
        assert name == "indicators"
        return _FakeQuery(self.indicator_rows)


def _client_for_reconcile(monkeypatch, indicator_rows, series_map):
    monkeypatch.setattr(main, "supabase", _FakeSupabase(indicator_rows))
    monkeypatch.setattr(main, "fetch_as_of", lambda iid, *a, **k: series_map.get(iid, []))
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    return TestClient(main.app)


def test_reconcile_concept_aligns_by_date_and_computes_spread(monkeypatch):
    monkeypatch.setattr(main, "supabase", _FakeSupabase([
        {"id": "a", "name": "A", "source": "X", "concept": "test_concept"},
        {"id": "b", "name": "B", "source": "Y", "concept": "test_concept"},
    ]))
    series = {
        "a": [{"obs_date": "2020-01-01", "value": 10.0}, {"obs_date": "2021-01-01", "value": 12.0},
              {"obs_date": "2022-01-01", "value": 14.0}, {"obs_date": "2023-01-01", "value": 99.0}],
        "b": [{"obs_date": "2020-01-01", "value": 11.0}, {"obs_date": "2021-01-01", "value": 12.5},
              {"obs_date": "2022-01-01", "value": 13.0}],
    }
    monkeypatch.setattr(main, "fetch_as_of", lambda iid, *a, **k: series[iid])
    members, rows = main.reconcile_concept("test_concept")
    assert len(rows) == 3  # 2023 excluded -- only "a" has it
    first = rows[0]
    assert first["obs_date"] == "2020-01-01"
    assert first["values"] == {"a": 10.0, "b": 11.0}
    assert first["spread"]["absolute"] == pytest.approx(1.0)
    assert first["spread"]["max_minus_min"] == pytest.approx(1.0)


def test_reconcile_concept_degrades_absolute_for_three_or_more_sources(monkeypatch):
    monkeypatch.setattr(main, "supabase", _FakeSupabase([
        {"id": "a", "name": "A", "source": "X", "concept": "c3"},
        {"id": "b", "name": "B", "source": "Y", "concept": "c3"},
        {"id": "c", "name": "C", "source": "Z", "concept": "c3"},
    ]))
    series = {
        "a": [{"obs_date": "2020-01-01", "value": 10.0}],
        "b": [{"obs_date": "2020-01-01", "value": 12.0}],
        "c": [{"obs_date": "2020-01-01", "value": 8.0}],
    }
    monkeypatch.setattr(main, "fetch_as_of", lambda iid, *a, **k: series[iid])
    _, rows = main.reconcile_concept("c3")
    assert rows[0]["spread"]["absolute"] is None
    assert rows[0]["spread"]["max_minus_min"] == pytest.approx(4.0)


def test_reconcile_endpoint_404_for_unknown_concept(monkeypatch):
    client = _client_for_reconcile(
        monkeypatch, [{"id": "a", "name": "A", "source": "X", "concept": "known_concept"}], {}
    )
    r = client.get("/api/v1/reconcile/not_a_real_concept")
    assert r.status_code == 404
    assert "known_concept" in r.json()["detail"]


def test_reconcile_endpoint_returns_divergence(monkeypatch):
    indicator_rows = [
        {"id": "a", "name": "A", "source": "X", "concept": "known_concept"},
        {"id": "b", "name": "B", "source": "Y", "concept": "known_concept"},
    ]
    series = {
        "a": [{"obs_date": "2020-01-01", "value": 10.0}],
        "b": [{"obs_date": "2020-01-01", "value": 15.0}],
    }
    client = _client_for_reconcile(monkeypatch, indicator_rows, series)
    r = client.get("/api/v1/reconcile/known_concept")
    assert r.status_code == 200
    body = r.json()
    assert body["concept"] == "known_concept"
    assert body["n"] == 1
    assert body["observations"][0]["spread"]["max_minus_min"] == pytest.approx(5.0)


def test_reconcile_warns_on_frequency_mismatch(monkeypatch):
    """Regression for #126: gdp_growth (NBS, quarterly) and imf_gdp_growth
    (IMF, annual) share obs_date by coincidence of date convention (both
    can land on YYYY-01-01) without describing the same real-world period
    -- a quarter's growth isn't the same thing as a full year's."""
    indicator_rows = [
        {"id": "gdp_growth", "name": "GDP Growth Rate", "source": "NBS", "concept": "gdp_growth_rate"},
        {"id": "imf_gdp_growth", "name": "GDP Growth, Annual (IMF)", "source": "IMF", "concept": "gdp_growth_rate"},
    ]
    series = {
        "gdp_growth": [{"obs_date": "2022-01-01", "value": 3.11}],
        "imf_gdp_growth": [{"obs_date": "2022-01-01", "value": 4.30}],
    }
    client = _client_for_reconcile(monkeypatch, indicator_rows, series)
    r = client.get("/api/v1/reconcile/gdp_growth_rate")
    assert r.status_code == 200
    body = r.json()
    assert "frequency_mismatch_warning" in body
    assert "quarterly" in body["frequency_mismatch_warning"]
    assert "annual" in body["frequency_mismatch_warning"]


def test_reconcile_no_warning_when_frequencies_match(monkeypatch):
    indicator_rows = [
        {"id": "a", "name": "A", "source": "X", "concept": "same_freq"},
        {"id": "b", "name": "B", "source": "Y", "concept": "same_freq"},
    ]
    series = {
        "a": [{"obs_date": "2020-01-01", "value": 10.0}],
        "b": [{"obs_date": "2020-01-01", "value": 11.0}],
    }
    client = _client_for_reconcile(monkeypatch, indicator_rows, series)
    r = client.get("/api/v1/reconcile/same_freq")
    assert "frequency_mismatch_warning" not in r.json()


def test_reconcile_index_groups_concepts(monkeypatch):
    indicator_rows = [
        {"id": "a", "name": "A", "source": "X", "concept": "c1"},
        {"id": "b", "name": "B", "source": "Y", "concept": "c1"},
        {"id": "c", "name": "C", "source": "Z", "concept": None},
    ]
    client = _client_for_reconcile(monkeypatch, indicator_rows, {})
    r = client.get("/api/v1/reconcile")
    assert r.status_code == 200
    concepts = {c["concept"]: c["indicators"] for c in r.json()["concepts"]}
    assert set(concepts.keys()) == {"c1"}
    assert len(concepts["c1"]) == 2


def test_reconcile_endpoint_422_when_no_overlap(monkeypatch):
    indicator_rows = [
        {"id": "a", "name": "A", "source": "X", "concept": "no_overlap"},
        {"id": "b", "name": "B", "source": "Y", "concept": "no_overlap"},
    ]
    series = {
        "a": [{"obs_date": "2020-01-01", "value": 10.0}],
        "b": [{"obs_date": "2021-01-01", "value": 11.0}],
    }
    client = _client_for_reconcile(monkeypatch, indicator_rows, series)
    r = client.get("/api/v1/reconcile/no_overlap")
    assert r.status_code == 422


def test_api_links_catalog_paths_are_absolute_v1_routes():
    for name, path in main.API_LINKS.items():
        assert path.startswith("/api/v1/"), f"{name} -> {path}"


# ── /api/v1/validate/csv — the Validation Layer as a service ──


def _validate(csv_text, indicator="inflation", strict=False):
    # Pass strict as a real bool: calling the endpoint directly (not via
    # FastAPI) would otherwise leave it as the Form(...) default, which is
    # truthy and would silently run in strict mode.
    upload = UploadFile(filename="t.csv", file=_io.BytesIO(csv_text.encode("utf-8")))
    return asyncio.run(main.validate_csv(_FakeRequest(), indicator_id=indicator, strict=strict, file=upload))


def test_validate_csv_accepts_clean_rows_and_never_writes():
    out = _validate("obs_date,value\n2024-01-01,28.9\n2024-02-01,31.7\n")
    assert out["rows_total"] == 2
    assert out["rows_valid"] == 2
    assert out["rows_rejected"] == 0
    assert out["written_to_database"] is False
    assert out["rows"][0]["normalized"]["value"] == 28.9


def test_validate_csv_reports_every_problem_not_just_the_first():
    out = _validate(
        "obs_date,value\n"
        "01/02/2024,10\n"        # bad date format
        "2024-03-01,abc\n"       # non-numeric value
        "2024-03-01,11\n"        # duplicate date
        "2099-01-01,12\n"        # future date
    )
    assert out["rows_total"] == 4
    assert out["rows_valid"] == 0          # every row has at least one problem
    assert out["rows_rejected"] == 4
    reasons = " ".join(r for row in out["rows"] if row["status"] == "rejected" for r in row["reasons"])
    assert "ISO date" in reasons
    assert "numeric" in reasons
    assert "duplicate" in reasons
    assert "future" in reasons


def test_validate_csv_rejects_unknown_indicator():
    with pytest.raises(HTTPException) as exc_info:
        _validate("obs_date,value\n2024-01-01,1\n", indicator="nope")
    assert exc_info.value.status_code == 404


def test_validate_csv_rejects_nan_and_infinity():
    out = _validate("obs_date,value\n2025-01-01,nan\n2025-02-01,inf\n2025-03-01,1e309\n2025-04-01,5.5\n")
    assert out["rows_valid"] == 1
    assert out["rows_rejected"] == 3
    reasons = " ".join(r for row in out["rows"] if row["status"] == "rejected" for r in row["reasons"])
    assert "finite" in reasons


def _csv_upload_client(monkeypatch):
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    return TestClient(main.app)


def _oversized_csv_text():
    row = "2024-01-01,1\n"
    rows_needed = main._MAX_CSV_UPLOAD_BYTES // len(row) + 1000
    text = "obs_date,value\n" + (row * rows_needed)
    assert len(text.encode("utf-8")) > main._MAX_CSV_UPLOAD_BYTES
    return text


def test_validate_csv_rejects_upload_over_the_size_cap(monkeypatch):
    client = _csv_upload_client(monkeypatch)
    r = client.post(
        "/api/v1/validate/csv",
        data={"indicator_id": "inflation"},
        files={"file": ("t.csv", _oversized_csv_text(), "text/csv")},
    )
    assert r.status_code == 413


def test_ingest_csv_rejects_upload_over_the_size_cap(monkeypatch):
    client = _csv_upload_client(monkeypatch)
    r = client.post(
        "/api/v1/ingest/csv",
        data={"indicator_id": "inflation"},
        files={"file": ("t.csv", _oversized_csv_text(), "text/csv")},
    )
    assert r.status_code == 413


def test_coverage_echoes_todays_date_as_end_when_unspecified(monkeypatch):
    """Regression for #37: /api/v1/coverage used to echo back the literal
    "2026-12-31" default forever; it must report the real resolved date."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    monkeypatch.setattr(main, "fetch", lambda *a, **k: [])
    client = TestClient(main.app)
    r = client.get("/api/v1/coverage")
    assert r.status_code == 200
    assert r.json()["end"] == date.today().isoformat()


def test_validate_csv_accepts_upload_under_the_size_cap(monkeypatch):
    client = _csv_upload_client(monkeypatch)
    r = client.post(
        "/api/v1/validate/csv",
        data={"indicator_id": "inflation"},
        files={"file": ("t.csv", "obs_date,value\n2024-01-01,28.9\n", "text/csv")},
    )
    assert r.status_code == 200
    assert r.json()["rows_valid"] == 1


def test_cbn_balance_sheet_indicators_are_in_naira_thousands_not_naira():
    """Regression for #5/#40/#79/#111/#135: these were labelled plain
    "Naira" (wrong by 1000x) despite being the same CBN Statement of
    Assets & Liabilities series the /api/v1/cbn-balance-sheet endpoint
    already correctly labelled "Naira Thousands". Cross-validated against
    real CBN figures (cbn_total_assets ~N81tn matches CBN's real ~N87tn
    total assets; cbn_currency_issued matches currency_circulation_full
    for the same month to within 0.01%; cbn_capital_subscribed's constant
    5,000,000 is exactly CBN's statutory N5,000,000,000 authorised capital
    read as thousands)."""
    for iid in ("cbn_total_assets", "cbn_total_liabilities", "cbn_gold",
                "cbn_currency_issued", "cbn_govt_deposits", "cbn_bankers_deposits",
                "cbn_capital_subscribed"):
        assert main.INDICATORS[iid]["unit"] == "Naira Thousands", iid


def test_currency_rate_indicators_say_naira_per_code_not_bare_ngn():
    """These were labelled plain "NGN" -- ambiguous, and not what
    shared.js's npeFormat() unit regex was already written to expect
    (it matches "per <3-letter code>"/"naira per", same convention the
    exchange_rate/nfem_* indicators already used). Fixed to "Naira per
    <CODE>" so these actually hit the formatting branch written for
    them instead of a generic fallback."""
    expected = {
        "cbn_usd_wdas_rate": "USD", "cbn_usd_ifem_rate": "USD", "cbn_usd_bdc_rate": "USD",
        "cbn_gbp_monthly_avg": "GBP", "cbn_eur_monthly_avg": "EUR", "cbn_cfa_monthly_avg": "CFA",
        "aed_buying": "AED", "cfa_central": "CFA", "chf_selling": "CHF", "cny_buying": "CNY",
        "dkk_central": "DKK", "eur_selling": "EUR", "gbp_buying": "GBP", "jpy_central": "JPY",
        "sar_selling": "SAR", "sdr_buying": "SDR", "usd_central": "USD", "waua_selling": "WAUA",
        "zar_buying": "ZAR",
    }
    for iid, code in expected.items():
        assert main.INDICATORS[iid]["unit"] == f"Naira per {code}", iid
    assert "NGN" != main.INDICATORS["aed_buying"]["unit"]


def test_observation_in_rejects_nan():
    with pytest.raises(ValidationError):
        main.ObservationIn(indicator_id="inflation", obs_date=date(2025, 1, 1), value=float("nan"))


# ── TTL cache primitives ──

def test_cache_roundtrip_and_ttl_expiry(monkeypatch):
    main._CACHE.clear()
    now = [1000.0]
    monkeypatch.setattr(main.time, "time", lambda: now[0])
    main._cache_put(("series", "x", "a", "b"), [{"v": 1}])
    assert main._cache_get(("series", "x", "a", "b")) == [{"v": 1}]
    now[0] += main._CACHE_TTL_SECONDS + 1
    assert main._cache_get(("series", "x", "a", "b")) is None
    main._CACHE.clear()


def test_cache_size_cap_evicts_oldest(monkeypatch):
    main._CACHE.clear()
    monkeypatch.setattr(main.time, "time", lambda: 1000.0)
    for i in range(main._CACHE_MAX_KEYS):
        main._cache_put(("k", i), i)
    main._cache_put(("k", "overflow"), "new")
    assert len(main._CACHE) <= main._CACHE_MAX_KEYS
    assert main._cache_get(("k", "overflow")) == "new"
    main._CACHE.clear()


def test_fetch_as_of_matches_fetch_output_shape(monkeypatch):
    main._CACHE.clear()

    class _RpcCall:
        def range(self, *a): return self
        def execute(self):
            class R:
                data = [{"obs_date": "2024-01-01", "value": 1.0}, {"obs_date": "2024-02-01", "value": 2.5}]
            return R()

    class _SB:
        def rpc(self, name, params):
            assert name == "observations_as_of"
            assert "p_indicator_id" in params and "p_as_of" in params
            return _RpcCall()

    monkeypatch.setattr(main, "supabase", _SB())
    result = main.fetch_as_of("inflation")
    assert result == [{"obs_date": "2024-01-01", "value": 1.0}, {"obs_date": "2024-02-01", "value": 2.5}]
    main._CACHE.clear()


def test_fetch_uses_cache(monkeypatch):
    main._CACHE.clear()
    calls = {"n": 0}
    class _Q:
        def __init__(self): pass
        def select(self, *a): return self
        def eq(self, *a): return self
        def gte(self, *a): return self
        def lte(self, *a): return self
        def order(self, *a): return self
        def range(self, *a): return self
        def execute(self):
            calls["n"] += 1
            class R:
                data = [{"obs_date": "2024-01-01", "value": 1, "source": "T"}]
            return R()
    class _SB:
        def table(self, *a): return _Q()
    monkeypatch.setattr(main, "supabase", _SB())
    a = main.fetch("inflation", "2024-01-01", "2024-12-31")
    b = main.fetch("inflation", "2024-01-01", "2024-12-31")
    assert a == b
    assert calls["n"] == 1  # second call served from cache
    main._CACHE.clear()


def test_fetch_defaults_end_to_today_not_a_stale_hardcoded_date(monkeypatch):
    """Regression for #37: end used to default to a literal 2026-12-31
    across ~20 endpoints, silently truncating data added after that date.
    end=None must resolve to today, not any fixed string."""
    main._CACHE.clear()
    seen = {}
    class _Q:
        def select(self, *a): return self
        def eq(self, *a): return self
        def gte(self, *a): return self
        def lte(self, *a, **kw):
            seen["end"] = a[-1] if a else kw.get("obs_date")
            return self
        def order(self, *a): return self
        def range(self, *a): return self
        def execute(self):
            class R:
                data = []
            return R()
    class _SB:
        def table(self, *a): return _Q()
    monkeypatch.setattr(main, "supabase", _SB())
    main.fetch("inflation", "2024-01-01", None)
    assert seen["end"] == date.today().isoformat()
    main._CACHE.clear()


def test_fetch_paginates_past_the_1000_row_cap(monkeypatch):
    """Regression: this Supabase project caps a single response at 1,000 rows
    regardless of how the query is built -- confirmed live against the daily
    oil series (3,997 real rows, silently truncated to 1,000, with `latest`
    landing on a stale date because the cutoff happens after ascending sort).
    fetch() must keep paging via .range() until a short page signals the end."""
    main._CACHE.clear()
    requested_ranges = []

    class _Q:
        def select(self, *a): return self
        def eq(self, *a): return self
        def gte(self, *a): return self
        def lte(self, *a): return self
        def order(self, *a): return self
        def range(self, start, end):
            requested_ranges.append((start, end))
            self._start = start
            return self
        def execute(self):
            # Two full 1,000-row pages, then a short final page of 200 --
            # mirrors the real shape (e.g. 2,200 total observations).
            if self._start == 0:
                page = [{"obs_date": f"d{i}", "value": i} for i in range(1000)]
            elif self._start == 1000:
                page = [{"obs_date": f"d{i}", "value": i} for i in range(1000, 2000)]
            else:
                page = [{"obs_date": f"d{i}", "value": i} for i in range(2000, 2200)]
            class R:
                pass
            R.data = page
            return R()

    class _SB:
        def table(self, *a): return _Q()

    monkeypatch.setattr(main, "supabase", _SB())
    data = main.fetch("cbn_crude_oil_price_daily", "2000-01-01", "2026-12-31")
    assert len(data) == 2200
    assert requested_ranges == [(0, 999), (1000, 1999), (2000, 2999)]
    main._CACHE.clear()


# ── Validation layer wired into the CSV endpoints (audit #31) ──

def _ingest(csv_text, indicator="inflation", strict=False, commit=False):
    upload = UploadFile(filename="t.csv", file=_io.BytesIO(csv_text.encode("utf-8")))
    return asyncio.run(main.ingest_csv(
        _FakeRequest(), indicator_id=indicator, source="TEST",
        commit=commit, strict=strict, file=upload))


def test_validate_csv_flags_out_of_range_as_warning_not_rejection():
    out = _validate("obs_date,value\n2024-01-01,20\n2024-02-01,5000\n")
    assert out["rows_valid"] == 2          # format-valid, so still writable
    assert out["rows_flagged"] == 1        # but the 5000% row is surfaced
    warned = [r for r in out["rows"] if r.get("warnings")]
    assert warned and "plausible maximum" in " ".join(warned[0]["warnings"])


def test_validate_csv_strict_turns_warning_into_rejection():
    upload = UploadFile(filename="t.csv", file=_io.BytesIO(b"obs_date,value\n2024-01-01,20\n2024-02-01,5000\n"))
    out = asyncio.run(main.validate_csv(_FakeRequest(), indicator_id="inflation", strict=True, file=upload))
    assert out["rows_rejected"] == 1
    assert out["strict"] is True


def test_ingest_csv_rejects_error_row_and_never_echoes_raw_row():
    with pytest.raises(HTTPException) as exc_info:
        _ingest("obs_date,value\n2024-01-01,20\n2099-01-01,21\n")  # future date -> error
    assert exc_info.value.status_code == 422
    detail = exc_info.value.detail
    assert detail["rows_rejected"] == 1
    # the raw CSV row/content must not be echoed back (audit #33)
    assert "problems" in detail and detail["problems"][0]["row"] == 3


def test_ingest_csv_accepts_clean_file():
    out = _ingest("obs_date,value\n2024-01-01,20\n2024-02-01,21\n")
    assert out["rows_processed"] == 2
    assert out["rows_flagged"] == 0


def test_ingest_csv_writes_but_flags_a_warned_row():
    out = _ingest("obs_date,value\n2024-01-01,20\n2024-02-01,5000\n")  # out-of-range warn
    assert out["rows_processed"] == 2      # written (not strict)
    assert out["rows_flagged"] == 1


def test_ingest_csv_strict_rejects_warned_row():
    with pytest.raises(HTTPException) as exc_info:
        _ingest("obs_date,value\n2024-01-01,20\n2024-02-01,5000\n", strict=True)
    assert exc_info.value.status_code == 422


def test_security_headers_present_on_every_response(monkeypatch):
    """Regression for #103/#140: no security headers were set anywhere."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    monkeypatch.setattr(main, "fetch", lambda *a, **k: [])
    client = TestClient(main.app)
    r = client.get("/api/v1/coverage")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "max-age=63072000" in r.headers["strict-transport-security"]
    assert r.headers["content-security-policy"] == "default-src 'none'"


def test_security_headers_skip_csp_on_docs_so_swagger_ui_still_loads(monkeypatch):
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    client = TestClient(main.app)
    r = client.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers
    assert r.headers["x-content-type-options"] == "nosniff"


def test_root_endpoint_list_and_version_are_derived_not_hardcoded(monkeypatch):
    """Regression for #50: root(), app.version and api_docs.html used to be
    three separately hand-maintained copies that all disagreed (17 vs 15 vs
    the real 28 routes/26 unique paths). root()'s list must come straight
    from the registered routes, and its version must match app.version."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    client = TestClient(main.app)
    r = client.get("/")
    body = r.json()
    assert body["version"] == main.app.version
    assert body["endpoints"] == main._registered_api_v1_paths(main.app)
    assert len(body["endpoints"]) >= 20  # sanity: not an empty/stale list
    assert all(p.startswith("/api/v1") for p in body["endpoints"])


def test_nfem_reports_per_field_units_not_one_blanket_label(monkeypatch):
    """Regression for #124: every /api/v1/nfem field used to be blanket-
    labelled "NGN per USD", which is wrong for deals_count (a Count) and
    turnover (plain USD, not a per-USD rate)."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    monkeypatch.setattr(main, "fetch_parallel", lambda ids, start, end: {i: [] for i in ids})
    client = TestClient(main.app)
    r = client.get("/api/v1/nfem")
    assert r.status_code == 200
    units = r.json()["units"]
    assert units["closing"] == "Naira per USD"
    assert units["deals_count"] == "Count"
    assert units["total_turnover"] == "USD"


def test_api_v1_base_path_no_longer_404s(monkeypatch):
    """Regression for #51/#104: about.html links to the bare /api/v1 base
    URL, which had no route registered and 404'd."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    client = TestClient(main.app)
    r = client.get("/api/v1")
    assert r.status_code == 200
    assert r.json()["name"] == "Nigerian Public Economic Data API"


def test_api_v1_analytics_no_overlap_returns_graceful_response_not_500(monkeypatch):
    """Regression for #45: max() on an empty list crashed with an
    unhandled 500 when inflation and exchange_rate had no shared dates."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    def fake_fetch(indicator_id, start, end):
        if indicator_id == "inflation":
            return [{"obs_date": "2020-01-01", "value": 1.0}]
        return [{"obs_date": "2021-01-01", "value": 2.0}]  # no shared date
    monkeypatch.setattr(main, "fetch", fake_fetch)
    client = TestClient(main.app)
    r = client.get("/api/v1/analytics")
    assert r.status_code == 200
    assert r.json()["pearson_correlation"] is None


def test_api_v1_analytics_interpretation_matches_actual_sign_and_strength(monkeypatch):
    """Regression for #45: the interpretation text always said "strong
    positive" regardless of the actual computed r."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    dates = ["2020-01-01", "2020-02-01", "2020-03-01"]
    def fake_fetch(indicator_id, start, end):
        if indicator_id == "inflation":
            return [{"obs_date": d, "value": v} for d, v in zip(dates, [1, 2, 3], strict=False)]
        return [{"obs_date": d, "value": v} for d, v in zip(dates, [10, 9, 8], strict=False)]  # inverse -> negative r
    monkeypatch.setattr(main, "fetch", fake_fetch)
    client = TestClient(main.app)
    r = client.get("/api/v1/analytics")
    body = r.json()["pearson_correlation"]
    assert body["r"] < 0
    assert "negative" in body["interpretation"]
    assert "positive" not in body["interpretation"]


def test_api_v1_analytics_averages_daily_fx_into_months_not_exact_date_match(monkeypatch):
    """Regression for #46: inflation is one value per month; exchange_rate
    is daily. The old code intersected exact date strings, so a month
    only counted at all if exchange_rate happened to have an observation
    on the 1st, and even then compared inflation's whole-month figure
    against that single arbitrary day's rate. Here January has no
    exchange_rate row on the 1st at all (so the old exact-match code
    would have dropped the whole month) and the daily rates vary widely
    within each month, so a correct fix must average them per month."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    def fake_fetch(indicator_id, start, end):
        if indicator_id == "inflation":
            return [{"obs_date": "2020-01-01", "value": 10.0}, {"obs_date": "2020-02-01", "value": 20.0}]
        return [  # no 2020-01-01 row at all; daily rates vary within each month
            {"obs_date": "2020-01-03", "value": 100.0}, {"obs_date": "2020-01-10", "value": 200.0},
            {"obs_date": "2020-02-01", "value": 300.0}, {"obs_date": "2020-02-15", "value": 500.0},
        ]
    monkeypatch.setattr(main, "fetch", fake_fetch)
    client = TestClient(main.app)
    r = client.get("/api/v1/analytics")
    body = r.json()
    assert body["pearson_correlation"]["n"] == 2  # both months present despite no Jan-1 fx row
    assert body["exchange_rate_peak"]["value"] == pytest.approx(400.0)  # mean(300, 500), not a single day
    assert "month" in body["exchange_rate_peak"]


def test_world_bank_connector_end_year_defaults_to_today_not_2026(monkeypatch):
    """Regression for #91: runner.py calls fetch() with no arguments, so a
    hardcoded end_year=2026 default would silently stop collecting any new
    World Bank data from 2027 onward."""
    import collectors.world_bank as wb_module
    seen_urls = []
    def fake_get(self, url):
        seen_urls.append(url)
        return [{}, []]
    monkeypatch.setattr(WorldBankConnector, "_get", fake_get)
    class FakeDate:
        @staticmethod
        def today():
            return date(2031, 6, 1)
    monkeypatch.setattr(wb_module.datetime, "date", FakeDate)
    list(WorldBankConnector().fetch())
    assert seen_urls
    assert all(":2031" in u for u in seen_urls)


def test_world_bank_connector_also_feeds_legacy_gdp_usd_id(monkeypatch):
    """Regression for #83: nothing collected gdp_usd going forward even
    though it's the same World Bank NY.GDP.MKTP.CD series (just scaled to
    USD Billions) the existing wb_gdp_usd id already fetches. gdp_usd uses
    annual Dec-31 (audit #84, matching every other gdp_* series), while
    wb_gdp_usd keeps World Bank's own Jan-1 convention."""
    def fake_get(self, url):
        if "NY.GDP.MKTP.CD" in url:
            return [{}, [{"date": "2025", "value": 290794361542.112}]]
        return [{}, []]
    monkeypatch.setattr(WorldBankConnector, "_get", fake_get)
    rows = list(WorldBankConnector().fetch())
    gdp_usd_rows = [r for r in rows if r["indicator_id"] == "gdp_usd"]
    wb_gdp_usd_rows = [r for r in rows if r["indicator_id"] == "wb_gdp_usd"]
    assert len(gdp_usd_rows) == 1
    assert gdp_usd_rows[0]["obs_date"] == "2025-12-31"
    assert gdp_usd_rows[0]["value"] == pytest.approx(290.794361542112)
    assert len(wb_gdp_usd_rows) == 1
    assert wb_gdp_usd_rows[0]["obs_date"] == "2025-01-01"
    assert wb_gdp_usd_rows[0]["value"] == pytest.approx(290794361542.112)


def _make_gdp_growth_workbook(rows_by_quarter):
    """Builds a minimal "real gdp growth rate %" sheet matching NBS's
    confirmed live layout: a sparse year row, a quarter-label row (with a
    trailing "Total" column that must be skipped), and a headline row
    found by label (not position) so a future rebasing's wording still
    matches. rows_by_quarter: ordered list of (year_or_None, quarter_label,
    value) -- year_or_None reuses the previous column's year, like the
    real sparse header row."""
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "real gdp growth rate %"
    ws.cell(3, 1, "Real Growth Rate (%)")
    year_row, quarter_row, headline_row = 6, 7, 63
    ws.cell(8, 1, "ACTIVITY SECTOR")
    ws.cell(headline_row, 1, " GDP at 2019 constant price")
    last_year = None
    for col, (year, label, value) in enumerate(rows_by_quarter, start=2):
        if year is not None and year != last_year:
            ws.cell(year_row, col, year)
            last_year = year
        ws.cell(quarter_row, col, label)
        ws.cell(headline_row, col, value)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_nbs_gdp_growth_parses_headline_row_and_skips_total_column():
    """Regression for #83: nothing collects gdp_growth going forward.
    Confirms the real sheet/row-label/column-header structure (captured
    live from NBS's own Q1 2025 and Q3 2026 GDP Tables files) parses into
    the right (year, quarter) -> value pairs, and that the annual "Total"
    column (not a real quarter) is never mistaken for one."""
    from collectors.nbs_gdp_growth import _parse_real_growth_rows

    xlsx_bytes = _make_gdp_growth_workbook([
        (2024, "Q1", 2.27), (None, "Q2", 3.48), (None, "Q3", 3.86),
        (None, "Q4", 3.76), (None, "Total", 3.35), (2025, "Q1", 3.13),
    ])
    rows = list(_parse_real_growth_rows(xlsx_bytes))
    assert rows == [
        (2024, "Q1", 2.27), (2024, "Q2", 3.48), (2024, "Q3", 3.86),
        (2024, "Q4", 3.76), (2025, "Q1", 3.13),
    ]


def test_nbs_gdp_growth_connector_stops_once_min_year_is_covered(monkeypatch):
    """Regression for the connector itself crawling all ~14 catalog
    resources every run (confirmed live: ~30 minutes against this slow
    server) when each report republishes ~2 trailing years of quarters --
    once a file's own earliest column reaches back to min_year, every
    older resource can only repeat quarters a newer one already gave us."""
    import json

    from collectors import nbs_gdp_growth as gg

    newest = _make_gdp_growth_workbook([(2025, "Q1", 3.13), (None, "Q2", 4.23)])
    resources = {"resources": [
        {"resource_id": "2", "filename": "newest.xlsx", "url": "http://x/newest"},
        {"resource_id": "1", "filename": "older.xlsx", "url": "http://x/older"},
    ]}

    def fake_get(url, timeout=60.0):
        if url == gg.RESOURCES_URL:
            return json.dumps(resources).encode()
        if url == "http://x/newest":
            return newest
        raise AssertionError(f"the older resource must never be fetched once min_year is covered, got {url}")

    monkeypatch.setattr(gg, "_get", fake_get)
    rows = list(gg.NBSGDPGrowthConnector().fetch(min_year=2025))
    by_date = {r["obs_date"]: r["value"] for r in rows}
    assert by_date == {"2025-03-31": pytest.approx(3.13), "2025-06-30": pytest.approx(4.23)}


def test_nbs_gdp_growth_connector_extracts_xlsx_from_zip(monkeypatch):
    """The newer quarterly resources bundle a .pdf and a .xlsx in one .zip
    (confirmed live for every quarter from Q2 2025 on) -- the .xlsx member
    must still be found and parsed."""
    import io
    import json
    import zipfile

    from collectors import nbs_gdp_growth as gg

    xlsx_bytes = _make_gdp_growth_workbook([(2025, "Q1", 3.13)])
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as z:
        z.writestr("Q1_2025_GDP_Report.pdf", b"%PDF-fake")
        z.writestr("Q1_2025_GDP.xlsx", xlsx_bytes)

    resources = {"resources": [
        {"resource_id": "1", "filename": "Q1_2025_GDP_Report.zip", "url": "http://x/zip"},
    ]}

    def fake_get(url, timeout=60.0):
        if url == gg.RESOURCES_URL:
            return json.dumps(resources).encode()
        assert url == "http://x/zip"
        return zip_buf.getvalue()

    monkeypatch.setattr(gg, "_get", fake_get)
    found = list(gg._iter_gdp_report_resources())
    assert len(found) == 1
    assert found[0][1] == "Q1_2025_GDP.xlsx"


def test_nbs_gdp_growth_connector_skips_resource_without_expected_sheet(monkeypatch):
    """A resource that doesn't have the "real gdp growth rate %" sheet at
    all (an older pre-rebasing-era format, or a parse failure) must be
    skipped, never guessed at or raised."""
    import io
    import json

    import openpyxl

    from collectors import nbs_gdp_growth as gg

    wb = openpyxl.Workbook()
    other_format = io.BytesIO()
    wb.save(other_format)

    resources = {"resources": [
        {"resource_id": "1", "filename": "old_format.xlsx", "url": "http://x/old"},
    ]}

    def fake_get(url, timeout=60.0):
        if url == gg.RESOURCES_URL:
            return json.dumps(resources).encode()
        return other_format.getvalue()

    monkeypatch.setattr(gg, "_get", fake_get)
    rows = list(gg.NBSGDPGrowthConnector().fetch(min_year=2025))
    assert rows == []


def test_gdp_sectors_is_marked_deprecated_and_points_to_gdp_real(monkeypatch):
    """Regression for #127: /api/v1/gdp-sectors only serves 7 of 57 real
    GDP-by-sector series with no indication a full replacement exists."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    monkeypatch.setattr(main, "fetch", lambda *a, **k: [])
    client = TestClient(main.app)
    r = client.get("/api/v1/gdp-sectors")
    assert r.status_code == 200
    body = r.json()
    assert body["deprecated"] is True
    assert "/api/v1/gdp-real" in body["deprecation_note"]
    assert body["_links"]["full_breakdown"]["href"].endswith("/api/v1/gdp-real")


def test_leadlag_reports_median_gap_and_frequencies_not_bare_lag_count(monkeypatch):
    """Regression for #47: "lag" used to be a bare count of shared-date
    steps with no indication of what one step of real time is. Must now
    report each indicator's curated frequency and the real median gap
    between the shared dates."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    dates = ["2024-01-01", "2024-02-01", "2024-03-01", "2024-04-01", "2024-05-01", "2024-06-01"]
    def fake_fetch(indicator_id, start, end):
        vals = [1, 2, 3, 4, 5, 6] if indicator_id == "inflation" else [2, 3, 4, 5, 6, 7]
        return [{"obs_date": d, "value": v} for d, v in zip(dates, vals, strict=False)]
    monkeypatch.setattr(main, "fetch", fake_fetch)
    client = TestClient(main.app)
    r = client.get("/api/v1/leadlag", params={"x": "inflation", "y": "exchange_rate"})
    assert r.status_code == 200
    body = r.json()
    assert body["x_frequency"] == main.INDICATORS["inflation"]["frequency"]
    assert body["y_frequency"] == main.INDICATORS["exchange_rate"]["frequency"]
    assert body["median_gap_days"] in (29, 30, 31)  # roughly monthly, as fed
    assert "levels_vs_change" in body
    assert body["levels_vs_change"]["best_lag_on_first_difference"] is not None


def test_coverage_defaults_to_full_history_not_2020(monkeypatch):
    """Regression for #49: a 2020-01-01 start default undercounted
    total_observations against the live database by roughly 3x, since
    many indicators' real history starts well before 2020."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    seen_starts = []
    def fake_fetch(indicator_id, start, end):
        seen_starts.append(start)
        return []
    monkeypatch.setattr(main, "fetch", fake_fetch)
    client = TestClient(main.app)
    r = client.get("/api/v1/coverage")
    assert r.status_code == 200
    assert r.json()["start"] == "1900-01-01"
    assert all(s == "1900-01-01" for s in seen_starts)


def test_coverage_staleness_respects_each_indicators_own_cadence(monkeypatch):
    """Audit #31/#129: /api/v1/coverage's per-indicator freshness must use
    each indicator's own declared frequency, not a flat day count -- a
    10-day-old daily series (exchange_rate) is stale, the identical 10-day
    gap on a quarterly series (gdp_growth) is not."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    ten_days_ago = (date.today() - timedelta(days=10)).isoformat()

    def fake_fetch(indicator_id, start, end):
        return [{"obs_date": ten_days_ago, "value": 1.0, "source": "TEST"}]
    monkeypatch.setattr(main, "fetch", fake_fetch)
    client = TestClient(main.app)
    r = client.get("/api/v1/coverage")
    assert r.status_code == 200
    by_id = {row["indicator_id"]: row for row in r.json()["indicators"]}
    assert by_id["exchange_rate"]["stale"] is True   # daily, 10 days late
    assert by_id["gdp_growth"]["stale"] is False      # quarterly, 10 days is normal


def test_export_csv_defaults_to_full_history_not_2020(monkeypatch):
    """Regression for #123: the site's own "Download CSV" buttons never
    pass ?start=, so export_indicator_csv's old 2020-01-01 default silently
    truncated every download -- empty for series like financial_statement's
    1960-2012 data, which is entirely before that cutoff."""
    monkeypatch.delenv("NPE_API_KEYS", raising=False)
    monkeypatch.setenv("NPE_RATE_LIMIT_PER_MIN", "1000")
    main._rate_state.clear()
    seen = {}
    def fake_fetch(indicator_id, start, end):
        seen["start"] = start
        return []
    monkeypatch.setattr(main, "fetch", fake_fetch)
    client = TestClient(main.app)
    r = client.get("/api/v1/export/cbn_annual_total_assets")
    assert r.status_code == 200
    assert seen["start"] == "1900-01-01"
    assert seen["start"] != "2020-01-01"
