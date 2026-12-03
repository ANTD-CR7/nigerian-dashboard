# NPEDATA - Forecasting and time-series analytics engine.
#
# Copyright 2026 Taoheed Abdulmanan Olaosebikan (Matric 22/10267,
# Computer Science, Caleb University, Lagos). Apache-2.0; see LICENSE/NOTICE.
# Provenance fingerprint 3b191f211c44c1286fd5ec5cf9ddb867988c33da3ea228040c9a7b53226c6966
#
# Pure-Python (no numpy/statsmodels) so it stays transparent, auditable and
# deployable on a minimal host. Every method is classical and its parameters
# are reported back to the caller - no black box, in keeping with the platform.

from __future__ import annotations

import math

Z_95 = 1.959963984540054  # two-sided 95% normal quantile

# Damped-trend factor (audit #95): plain Holt-Winters adds the full fitted
# trend again at every future step, so a strong recent trend runs away
# linearly forever -- a well-known failure mode (Gardner & McKenzie's
# damped-trend method is the standard fix). A single fixed, conservative
# value is used rather than grid-searching it too: the existing
# alpha/beta/gamma grid search is already a documented CPU cost concern
# (#8, 729 combinations per call); adding a phi dimension would multiply
# that further for comparatively little benefit over one reasonable
# literature default. 0.98 is light damping -- barely visible over the
# platform's typical 3-6 period forecast horizon, but it stops a longer
# horizon from extrapolating a trend indefinitely.
PHI = 0.98


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def season_length_for(frequency: str) -> int:
    """Seasonal period implied by a series' frequency. 0 = non-seasonal."""
    return {
        "monthly": 12,
        "quarterly": 4,
        "daily": 7,      # weekly seasonality
        "weekly": 52,
    }.get((frequency or "").lower(), 0)


# --------------------------------------------------------------------------- #
#  Holt-Winters exponential smoothing (additive), with a coarse grid search   #
#  over the smoothing constants and normal-approximation prediction bands.    #
# --------------------------------------------------------------------------- #
def _hw_run(values, alpha, beta, gamma, m, phi=1.0):
    """One additive Holt-Winters pass. Returns (fitted, level, trend, season).

    phi is the damped-trend factor (Gardner & McKenzie): phi=1.0 is plain,
    undamped Holt-Winters (every future period gets the full trend added
    again, so a strong recent trend runs away linearly forever); phi<1.0
    shrinks the trend's contribution at each further step (audit #95)."""
    n = len(values)
    if m and n >= 2 * m:
        level = _mean(values[:m])
        # initial trend: average per-step change between the first two seasons
        trend = sum((values[m + i] - values[i]) for i in range(m)) / (m * m)
        season = [values[i] - level for i in range(m)]
    else:
        m = 0
        level = values[0]
        trend = (values[1] - values[0]) if n > 1 else 0.0
        season = []

    fitted = []
    for t in range(n):
        s = season[t % m] if m else 0.0
        fitted.append(level + phi * trend + s)
        y = values[t]
        if m:
            new_level = alpha * (y - s) + (1 - alpha) * (level + phi * trend)
            new_trend = beta * (new_level - level) + (1 - beta) * phi * trend
            season[t % m] = gamma * (y - new_level) + (1 - gamma) * s
            level, trend = new_level, new_trend
        else:
            new_level = alpha * y + (1 - alpha) * (level + phi * trend)
            trend = beta * (new_level - level) + (1 - beta) * phi * trend
            level = new_level
    return fitted, level, trend, season, m


def _sse(values, fitted):
    return sum((v - f) ** 2 for v, f in zip(values, fitted, strict=False))


def holt_winters(values, m: int, periods: int, ci: float = 0.95):
    """Additive Holt-Winters forecast with prediction intervals.

    Smoothing constants alpha/beta/gamma are chosen by a coarse grid search
    that minimises in-sample squared error, so the fit is data-driven yet
    fully reported. Falls back to Holt's linear trend when the series is too
    short for a full seasonal cycle.
    """
    n = len(values)
    if n == 0:
        return {"method": "no_data", "seasonal": False, "season_length": 0,
                "params": {"alpha": None, "beta": None, "gamma": None},
                "residual_std_error": 0.0, "confidence": ci, "fitted": [], "forecast": []}
    grid = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
    use_season = bool(m and n >= 2 * m)
    best = None
    for a in grid:
        for b in grid:
            gammas = grid if use_season else [0.0]
            for g in gammas:
                fitted, level, trend, season, mm = _hw_run(values, a, b, g, m if use_season else 0, PHI)
                err = _sse(values, fitted)
                if best is None or err < best[0]:
                    best = (err, a, b, g, fitted, level, trend, season, mm)

    err, a, b, g, fitted, level, trend, season, mm = best
    # residual standard error (one-step), guard against tiny samples
    dof = max(1, n - (3 if mm else 2))
    resid_sd = math.sqrt(err / dof)
    z = Z_95 if abs(ci - 0.95) < 1e-6 else _z_for(ci)

    forecast = []
    for h in range(1, periods + 1):
        s = season[(n + h - 1) % mm] if mm else 0.0
        # Damped trend (audit #95): sum of phi^1..phi^h, not a plain h*trend
        # -- each further step adds a little less of the trend than the
        # last, instead of linearly compounding it forever.
        trend_contribution = trend * PHI * (1 - PHI ** h) / (1 - PHI)
        point = level + trend_contribution + s
        # bands widen with the square root of the horizon (naive but honest)
        band = z * resid_sd * math.sqrt(h)
        forecast.append({
            "step": h,
            "value": round(point, 4),
            "lower": round(point - band, 4),
            "upper": round(point + band, 4),
        })

    return {
        "method": "holt_winters_additive" if mm else "holt_linear_trend",
        "seasonal": bool(mm),
        "season_length": mm,
        "params": {"alpha": a, "beta": b, "gamma": g if mm else None},
        "residual_std_error": round(resid_sd, 4),
        "confidence": ci,
        "fitted": [round(f, 4) for f in fitted],
        "forecast": forecast,
    }


def _z_for(ci: float) -> float:
    """Inverse normal CDF (two-sided) via Acklam's rational approximation."""
    p = 1 - (1 - ci) / 2
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
               (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    q = math.sqrt(-2 * math.log(1 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
           ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)


# --------------------------------------------------------------------------- #
#  Classical additive seasonal decomposition (trend = centred moving average) #
# --------------------------------------------------------------------------- #
def seasonal_decompose(values, m: int):
    """Additive decomposition: value = trend + seasonal + residual."""
    n = len(values)
    if not m or n < 2 * m:
        return {"seasonal_detected": False, "reason": "series too short for a full seasonal cycle"}

    # centred moving average for the trend
    trend = [None] * n
    half = m // 2
    for i in range(half, n - half):
        if m % 2 == 0:
            window = values[i - half:i + half + 1]
            avg = (sum(window) - 0.5 * window[0] - 0.5 * window[-1]) / m
        else:
            avg = _mean(values[i - half:i + half + 1])
        trend[i] = avg

    # seasonal component: average detrended value per season index, then centre
    detr = [(values[i] - trend[i]) if trend[i] is not None else None for i in range(n)]
    seasonal_idx = []
    for k in range(m):
        vals = [detr[i] for i in range(k, n, m) if detr[i] is not None]
        seasonal_idx.append(_mean(vals) if vals else 0.0)
    centre = _mean(seasonal_idx)
    seasonal_idx = [s - centre for s in seasonal_idx]

    seasonal = [seasonal_idx[i % m] for i in range(n)]
    residual = [
        (values[i] - trend[i] - seasonal[i]) if trend[i] is not None else None
        for i in range(n)
    ]
    # strength of seasonality (0..1), a la Wang/Hyndman
    resid_clean = [r for r in residual if r is not None]
    detr_clean = [values[i] - trend[i] for i in range(n) if trend[i] is not None]
    var_resid = _variance(resid_clean)
    var_detr = _variance(detr_clean)
    strength = max(0.0, 1 - var_resid / var_detr) if var_detr else 0.0

    return {
        "seasonal_detected": True,
        "season_length": m,
        "seasonal_strength": round(strength, 4),
        "trend": [round(t, 4) if t is not None else None for t in trend],
        "seasonal": [round(s, 4) for s in seasonal],
        "residual": [round(r, 4) if r is not None else None for r in residual],
        "seasonal_indices": [round(s, 4) for s in seasonal_idx],
    }


def _variance(xs):
    if len(xs) < 2:
        return 0.0
    mu = _mean(xs)
    return sum((x - mu) ** 2 for x in xs) / (len(xs) - 1)


# --------------------------------------------------------------------------- #
#  The Rater: disclosed, mechanical statistics on an indicator's own vintage- #
#  correct history. MIN_HISTORY_OBSERVATIONS is the actual precondition for   #
#  the normal-approximation math below to be meaningful, not an arbitrary     #
#  borrowed number - below it, these functions are not called at all.         #
# --------------------------------------------------------------------------- #
MIN_HISTORY_OBSERVATIONS = 30


def insufficient_history(n: int, minimum: int = MIN_HISTORY_OBSERVATIONS) -> dict | None:
    """None if n is enough to rate; otherwise the refusal payload."""
    if n >= minimum:
        return None
    return {"insufficient_history": True, "observations_available": n, "minimum_required": minimum}


def percentile_rank(values: list) -> dict:
    """Where the latest value sits in its own full history (mean-rank: ties
    split evenly so the latest value doesn't bias itself toward the 100th)."""
    n = len(values)
    latest = values[-1]
    below = sum(1 for v in values if v < latest)
    tied = sum(1 for v in values if v == latest)
    pct = (below + 0.5 * tied) / n * 100
    return {"value": latest, "percentile": round(pct, 2), "n": n}


def z_score(values: list) -> dict:
    """Standard score of the latest value against the series' own mean/std-dev."""
    n = len(values)
    mean = _mean(values)
    std = math.sqrt(_variance(values))
    z = (values[-1] - mean) / std if std else 0.0
    return {
        "value": values[-1],
        "mean": round(mean, 4),
        "std_dev": round(std, 4),
        "z_score": round(z, 4),
        "n": n,
    }


def move_significance(values: list, z_threshold: float = 2.0) -> dict:
    """Is the latest period-over-period move unusual? Builds the diff series
    and reuses z_score on it rather than recomputing mean/std inline. Flags at
    2 standard deviations (~95% historical range).

    Audit #48: this p-value treats each diff as an independent draw, which
    understates significance for autocorrelated series (e.g. a run of
    same-direction moves during a sustained trend) -- there's no HAC/
    effective-N correction. "approx_" in the key name plus this caveat are
    the fix; a full correction needs an effective sample size this function
    doesn't have enough context to estimate on its own."""
    diffs = [values[i] - values[i - 1] for i in range(1, len(values))]
    stats = z_score(diffs)  # "value" here is the latest diff
    z = stats["z_score"]
    p_two_sided = 1 - math.erf(abs(z) / math.sqrt(2))
    return {
        "latest_move": round(diffs[-1], 4),
        "mean_move": stats["mean"],
        "std_dev_move": stats["std_dev"],
        "z_score": z,
        "threshold": z_threshold,
        "significant": abs(z) >= z_threshold,
        "approx_p_value": round(p_two_sided, 4),
        "n_moves": stats["n"],
        "note": "Approximate: assumes independent moves, so this understates significance if the series is trending (autocorrelated).",
    }


# --------------------------------------------------------------------------- #
#  Lead / lag cross-correlation between two aligned series.                    #
# --------------------------------------------------------------------------- #
def _pearson(x, y):
    n = len(x)
    if n < 2:
        return 0.0
    mx, my = _mean(x), _mean(y)
    num = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=False))
    den = math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))
    return num / den if den else 0.0


def cross_correlation(x, y, max_lag: int):
    """Correlation of x with y shifted by each lag in [-max_lag, +max_lag].

    A positive best_lag means x leads y (x's past predicts y). Useful for
    'does the exchange rate lead inflation?' style questions.
    """
    n = min(len(x), len(y))
    x, y = x[:n], y[:n]
    # Cap the lag so at least half the series always overlaps, and require a
    # minimum overlap per lag - otherwise a handful of points at an extreme lag
    # produce a spurious r of +/-1 that looks like a strong lead but is noise.
    min_overlap = 4
    max_lag = max(0, min(max_lag, n // 2))
    results = []
    for lag in range(-max_lag, max_lag + 1):
        if lag < 0:      # y leads x
            a, b = x[-lag:], y[:n + lag]
        elif lag > 0:    # x leads y
            a, b = x[:n - lag], y[lag:]
        else:
            a, b = x, y
        if len(a) >= min_overlap:
            results.append({"lag": lag, "r": round(_pearson(a, b), 4), "n": len(a)})
    best = max(results, key=lambda d: abs(d["r"])) if results else {"lag": 0, "r": 0.0, "n": n}
    if best["lag"] > 0:
        lead = "x_leads_y"
    elif best["lag"] < 0:
        lead = "y_leads_x"
    else:
        lead = "contemporaneous"
    return {"max_lag": max_lag, "correlations": results, "best": best, "relationship": lead}
