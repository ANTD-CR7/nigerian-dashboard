# NPEDATA - collection runner.
#
# Copyright 2026 Taoheed Abdulmanan Olaosebikan. Apache-2.0.
# Provenance fingerprint 3b191f211c44c1286fd5ec5cf9ddb867988c33da3ea228040c9a7b53226c6966
#
# Runs the connectors, normalises the result, and writes a dated JSON snapshot
# for review. It only writes to the live database when NPE_COLLECT_WRITE=true
# AND Supabase credentials are present - demo-safe by default, exactly like the
# API's ingestion path.
#
#   python -m collectors.runner            # collect -> data/collected/*.json
#   python -m collectors.runner --write    # also upsert into Supabase

from __future__ import annotations

import argparse
import datetime
import json
import os
from pathlib import Path

import validation
from indicators_config import INDICATORS

from .base import normalize
from .budget_office import BudgetOfficeConnector
from .cbn_assets_liabilities import CBNAssetsLiabilitiesConnector
from .cbn_discount_window import CBNDiscountWindowConnector
from .cbn_exchange_rates import CBNExchangeRatesConnector
from .cbn_financial_data import CBNFinancialDataConnector
from .cbn_five_year_statement import CBNFiveYearStatementConnector
from .cbn_inflation import CBNInflationConnector
from .cbn_int_payments import CBNIntPaymentsConnector
from .cbn_interbank import CBNInterbankRatesConnector
from .cbn_macro_indicators import CBNMoneyAndCreditConnector, CBNMoneyMarketConnector
from .cbn_monthly_avg_fx import CBNMonthlyAvgFXConnector
from .cbn_mpc_communique import CBNMPCCommuniqueConnector
from .cbn_nfem import CBNNFEMConnector
from .cbn_nofr import CBNNOFRConnector
from .cbn_nofri import CBNNOFRIConnector
from .cbn_nominal_gdp import CBNNominalGDPConnector
from .cbn_oil import CBNDailyOilConnector, CBNOilConnector
from .cbn_omo import CBNOMOConnector
from .cbn_real_gdp import CBNRealGDPConnector
from .cbn_reserves import CBNReservesConnector
from .cbn_securities import CBNFGNBondConnector, CBNNTBConnector
from .dmo_public_debt import DMOPublicDebtConnector
from .nbs_cpi_state import NBSCPIStateConnector
from .nbs_gdp_growth import NBSGDPGrowthConnector
from .sources_scaffold import CBNConnector, NBSConnector
from .world_bank import WorldBankConnector

DEFAULT_CONNECTORS = [
    WorldBankConnector(), CBNOilConnector(), CBNDailyOilConnector(),
    CBNDiscountWindowConnector(), CBNMoneyAndCreditConnector(), CBNMoneyMarketConnector(),
    CBNNTBConnector(), CBNFGNBondConnector(), CBNNOFRConnector(), CBNNOFRIConnector(), CBNInterbankRatesConnector(),
    CBNExchangeRatesConnector(), CBNNFEMConnector(), CBNFinancialDataConnector(), CBNOMOConnector(),
    CBNNominalGDPConnector(), CBNRealGDPConnector(), CBNInflationConnector(), CBNIntPaymentsConnector(),
    CBNMonthlyAvgFXConnector(), CBNReservesConnector(), CBNAssetsLiabilitiesConnector(), CBNFiveYearStatementConnector(),
    NBSCPIStateConnector(), DMOPublicDebtConnector(), BudgetOfficeConnector(), NBSGDPGrowthConnector(),
    CBNMPCCommuniqueConnector(),
    CBNConnector(), NBSConnector(),
    # Audit #92: FMDQNIBORConnector is intentionally NOT registered here --
    # FMDQ's own site requires a redistribution licence for NIBOR that this
    # project doesn't have (confirmed live 2026-12-07). The connector and its
    # tests are kept in case a licence is obtained later. See main.py's
    # INDICATORS comment and project/database/corrections/2026-12-07_fmdq_nibor_licence_removal.sql.
]


def run(connectors=None, out_dir="data/collected", write_db=False, stamp=None, validate_mode=None):
    connectors = connectors or DEFAULT_CONNECTORS
    # Validation layer (audit #31). Modes: "off" (format/dedupe only, legacy),
    # "warn" (default -- write everything but surface suspicious rows as
    # flagged for review), "strict" (hold flagged rows too; write only clean).
    validate_mode = (validate_mode or os.environ.get("NPE_VALIDATION", "warn")).lower()
    per_source = {}
    errors = {}
    write_errors = {}
    all_clean = []
    total_dropped = 0
    total_conflicts = 0
    total_flagged = 0
    total_rejected = 0
    all_flagged = []
    all_rejected = []
    written = 0
    all_ordering_issues = []
    units = {iid: meta.get("unit") for iid, meta in INDICATORS.items()}

    # Audit #117/#116: a same-date cross-series relationship (low <= mid <=
    # high) that validate_batch can't see, since it only checks one
    # indicator_id's own history. The #116 currency triplets were initially
    # suspected to be a parsing defect (power-of-10 errors) rather than a
    # simple ordering issue -- investigated and ruled out: CBN's own raw API
    # response already contains these magnitude errors verbatim (confirmed
    # live, no comma/decimal corruption in this collector's parsing), so
    # there's nothing to fix in cbn_exchange_rates.py. They're real,
    # already-live data-quality issues this flags for review, same as NFEM.
    _CCY_CODES = ("aed", "cfa", "chf", "cny", "dkk", "eur", "gbp", "jpy",
                  "sar", "sdr", "usd", "waua", "zar")
    ORDERING_TRIPLETS = [
        ("nfem_lowest", "nfem_closing", "nfem_highest"),
    ] + [(f"{ccy}_buying", f"{ccy}_central", f"{ccy}_selling") for ccy in _CCY_CODES]

    for c in connectors:
        # One failing connector (e.g. a broken scraper) must not abort the whole
        # run or lose the data from the healthy ones.
        try:
            rows = list(c.fetch())
        except Exception as exc:
            per_source[c.name] = 0
            errors[c.name] = f"{type(exc).__name__}: {exc}"
            continue

        clean, dropped, conflicts = normalize(rows)
        total_dropped += dropped
        total_conflicts += conflicts
        if conflicts:
            # Audit #121: a (indicator_id, obs_date) pair with two different
            # raw values was silently decided by last-write-wins -- loud here
            # for the same reason flagged/rejected validation rows are loud.
            print(f"[normalize] {c.name}: {conflicts} (indicator_id, obs_date) "
                  f"pair(s) had conflicting values, resolved last-write-wins")

        for low_id, mid_id, high_id in ORDERING_TRIPLETS:
            violations = validation.check_ordering_triplet(
                clean, low_id=low_id, mid_id=mid_id, high_id=high_id,
            )
            if violations:
                # Flag only -- never reject/alter. With three legs, an
                # ordering violation doesn't say which one is wrong without
                # checking the primary source for that date (CLAUDE.md hard
                # rule #2).
                print(f"[ordering] {c.name}: {len(violations)} date(s) break "
                      f"{low_id} <= {mid_id} <= {high_id}, needs primary-source review")
                all_ordering_issues.extend({"triplet": [low_id, mid_id, high_id], **v} for v in violations)

        # Plausibility validation on top of normalize()'s format/dedupe checks.
        if validate_mode == "off":
            to_write = clean
        else:
            accepted, flagged, rejected, vreport = validation.validate_batch(clean, units=units)
            total_flagged += len(flagged)
            total_rejected += len(rejected)
            all_flagged.extend(vreport["flagged_detail"])
            all_rejected.extend(vreport["rejected_detail"])
            if flagged or rejected:
                # Loud, so the scheduled run's log makes problems visible
                # instead of silently writing them (the #31 failure mode).
                print(f"[validation] {c.name}: {len(flagged)} flagged, "
                      f"{len(rejected)} rejected (mode={validate_mode})")
            # warn: write accepted + flagged (surfaced, not hidden).
            # strict: hold flagged too -- write only clean rows.
            to_write = accepted + flagged if validate_mode == "warn" else accepted

        per_source[c.name] = len(to_write)
        all_clean.extend(to_write)

        # Writing is per-connector too, for the same reason: one connector's
        # bad batch (e.g. a numeric overflow) must not abort every other
        # connector's write in the same run -- this matters most for the
        # weekly scheduled run, where nobody is watching it live.
        if write_db:
            try:
                written += _upsert(to_write)
            except Exception as exc:
                write_errors[c.name] = f"{type(exc).__name__}: {exc}"

    stamp = stamp or datetime.date.today().isoformat()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"collected_{stamp}.json"
    snapshot = {
        "collected_at": stamp,
        "rows": len(all_clean),
        "dropped_invalid": total_dropped,
        "duplicate_conflicts": total_conflicts,
        "validation_mode": validate_mode,
        "flagged": total_flagged,
        "rejected_by_validation": total_rejected,
        "flagged_detail": all_flagged,
        "rejected_detail": all_rejected,
        "ordering_issues": all_ordering_issues,
        "per_source": per_source,
        "errors": errors,
        "write_errors": write_errors,
        "observations": all_clean,
    }
    path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

    summary = {
        "rows": len(all_clean),
        "dropped": total_dropped,
        "duplicate_conflicts": total_conflicts,
        "validation_mode": validate_mode,
        "flagged": total_flagged,
        "rejected_by_validation": total_rejected,
        "ordering_issues": len(all_ordering_issues),
        "per_source": per_source,
        "errors": errors,
        "write_errors": write_errors,
        "snapshot": str(path),
        "written_to_db": written,
    }
    return summary


def _chunked(rows, size=500):
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


def _fetch_existing_values(client, indicator_ids) -> dict:
    """Returns {(indicator_id, obs_date): value} for every observation
    currently stored under indicator_ids -- used by _upsert to skip rows
    whose value hasn't actually changed (audit #29/#122). Paginated via
    .range() since every connector re-fetches its full history on every
    run, so a long-running daily series (e.g. the exchange-rate feed's
    ~5,000 rows per currency) would otherwise exceed PostgREST's default
    1,000-row response cap."""
    existing: dict = {}
    page_size = 1000
    offset = 0
    while True:
        resp = (
            client.table("observations")
            .select("indicator_id,obs_date,value")
            .in_("indicator_id", sorted(indicator_ids))
            .range(offset, offset + page_size - 1)
            .execute()
        )
        page = resp.data or []
        for row in page:
            existing[(row["indicator_id"], row["obs_date"])] = row["value"]
        if len(page) < page_size:
            break
        offset += page_size
    return existing


def _value_changed(existing_value, new_value) -> bool:
    """True if new_value actually differs from what's already stored, at
    the `value` column's own precision (NUMERIC(20,4)).

    Audit #108: the #29/#122 incremental-write guard this feeds compared
    raw Python floats. A value round-tripping through a connector's own
    parsing (an xlsx cell, a computed float, ...) typically isn't the
    exact same float as the already-rounded value PostgREST returns --
    143.0053 vs 143.00529999999998, say -- so the old `!=` comparison
    called that "changed" and wrote a fresh, functionally identical
    vintage row. Confirmed live: ~98% of "changed" rows even after #122
    landed were this, not a real revision -- the actual reason
    observation_vintages hit 2M+ rows (441MB total DB, against Supabase's
    500MB free-tier cap) for data that overwhelmingly never changes."""
    if existing_value is None:
        return True
    try:
        return round(float(existing_value), 4) != round(float(new_value), 4)
    except (TypeError, ValueError):
        return existing_value != new_value


def _upsert(rows) -> int:
    """Upsert observations into Supabase. Guarded twice: requires the explicit
    flag AND credentials; otherwise it is a no-op.

    Uses SUPABASE_SERVICE_KEY, not SUPABASE_KEY: anon is read-only as of the
    LOCKDOWN migration in project/database/setup.sql (audit finding #1/#107
    -- this previously wrote with the anon key while RLS was disabled on
    every table it touched).

    Incremental writes (audit #29/#122): every connector re-fetches its full
    history on every run (`start_year` only trims how far back a connector
    looks, not whether it re-sends rows it already sent before), so writing
    every row to observation_vintages unconditionally meant >70k rows/day
    across the full connector roster, which compounds to >25M/year in an
    append-only, never-pruned table for data that mostly never changes day
    to day. Only rows whose value actually differs from what's already
    stored (or that are new) get a vintage entry and an observations write;
    unchanged rows are skipped entirely.

    This function is only ever called once the caller has already decided
    to write (run(write_db=True), itself gated on --write/NPE_COLLECT_WRITE
    at the CLI level) -- by this point, a missing/invalid credential is a
    misconfiguration, not an intentional demo-safe no-op, and must fail
    loudly. For ~2 weeks this instead silently `return`ed 0 with no
    exception and no log line, so the scheduled collector reported
    "success" every single day while writing nothing at all -- caught only
    by chance, not by anything in this codebase. See run()'s write_errors
    handling and main()'s exit code for how this propagates to a failed,
    visibly red GitHub Actions run instead of a silent no-op."""
    if os.environ.get("NPE_COLLECT_WRITE", "").lower() != "true":
        return 0
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_KEY")
    if not url or not key:
        missing = [name for name, val in (("SUPABASE_URL", url), ("SUPABASE_SERVICE_KEY", key)) if not val]
        raise RuntimeError(
            f"NPE_COLLECT_WRITE=true but {', '.join(missing)} is not set -- "
            "writes were requested but cannot happen. Refusing to silently "
            "no-op (this exact gap let the collector report \"success\" for "
            "~2 weeks while writing zero rows)."
        )
    try:
        from supabase import create_client
    except ImportError as exc:
        raise RuntimeError("NPE_COLLECT_WRITE=true but the supabase package is not installed") from exc
    client = create_client(url, key)
    if not rows:
        return 0
    existing = _fetch_existing_values(client, {r["indicator_id"] for r in rows})
    changed = [r for r in rows if _value_changed(existing.get((r["indicator_id"], r["obs_date"])), r["value"])]
    # Chunked at 500 (matches project/database/seed/load_seed.py's
    # already-proven-safe batch size) so a large connector (e.g. a daily
    # series with thousands of rows) doesn't send one oversized request.
    # Each chunk still does vintages-then-observations before the next chunk
    # starts: the Ledger ordering guarantee now holds per-chunk rather than
    # only across the whole batch -- strictly safer, not a regression, since
    # every earlier chunk is already safely committed if a later one fails.
    for batch in _chunked(changed):
        if batch:
            client.table("observation_vintages").insert([
                {
                    "indicator_id": r["indicator_id"],
                    "obs_date": r["obs_date"],
                    "value": r["value"],
                    "source": r["source"],
                }
                for r in batch
            ]).execute()
            client.table("observations").upsert(batch, on_conflict="indicator_id,obs_date").execute()
    return len(changed)


def main():
    ap = argparse.ArgumentParser(description="Collect NPEDATA source data.")
    ap.add_argument("--write", action="store_true", help="also upsert into Supabase (needs NPE_COLLECT_WRITE=true + creds)")
    ap.add_argument("--out", default="data/collected", help="snapshot output directory")
    args = ap.parse_args()
    summary = run(write_db=args.write, out_dir=args.out)
    print(json.dumps(summary, indent=2))
    # A write was requested but every connector's write raised (e.g. a
    # missing/invalid credential) -- this must fail the whole job (a red
    # GitHub Actions run, which GitHub emails the repo owner about by
    # default) rather than exit 0 and look identical to a normal day with
    # nothing to update. See _upsert()'s docstring for the incident this
    # closes: a missing SUPABASE_SERVICE_KEY secret caused ~2 weeks of
    # silently writing zero rows while every run reported "success".
    if args.write and summary["write_errors"]:
        raise SystemExit(
            f"collectors.runner: write_errors on {len(summary['write_errors'])} "
            f"connector(s), see above -- failing the job so this cannot go unnoticed again."
        )


if __name__ == "__main__":
    main()
