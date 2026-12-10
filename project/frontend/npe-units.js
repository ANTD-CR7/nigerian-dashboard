/*!
 * NPEDATA — unit/value formatting, shared by every page AND embed.html.
 *
 * Copyright 2026 Taoheed Abdulmanan Olaosebikan. All original code by the author.
 * Licensed under the Apache License, Version 2.0 — see LICENSE and NOTICE.
 *
 * Audit #111/#112/#135: this logic used to live twice -- once in
 * shared.js, and once as a hand-maintained "kept in sync" copy inside
 * embed.html (which can't load shared.js itself, since shared.js's
 * clickjacking defense breaks out of the very iframe embed.html exists to
 * be loaded into). Two copies of the exact same regexes/scale tables is
 * exactly how audit #79's 1,000x CBN balance-sheet bug could silently
 * drift between surfaces. This file has zero DOM dependency by design,
 * so both shared.js and embed.html can load it directly with no risk of
 * breaking embed.html's frameability, and tests/js/ can load it directly
 * too with no sentinel-slicing needed.
 */

/* Many CBN balance-sheet series are stored in scaled Naira (thousands or
   millions). The DB's `indicators.unit` metadata mislabels ~29 of them as
   plain "Naira"/"NGN" with no scale (audit #79) -- so they rendered 1000x
   too small. The companion correction SQL
   (project/database/corrections/2026-11-30_cbn_unit_labels.sql) fixes the
   metadata to match main.py's curated units; the id set below is the
   independent backstop (same design intent as before) so these render at
   the right scale even before that SQL is applied. Every id was
   magnitude-checked against real CBN balance-sheet figures
   (#5/#40/#79/#111/#135). npeFormat converts to base Naira, then abbreviates
   adaptively (K/M/B/T). */
var NPE_NAIRA_THOUSANDS = {
  cbn_bankers_deposits: 1, cbn_capital_subscribed: 1, cbn_convertible_currencies: 1,
  cbn_currency_issued: 1, cbn_debt_service_payments: 1, cbn_fed_govt_securities: 1,
  cbn_fixed_assets: 1, cbn_general_reserves: 1, cbn_gold: 1, cbn_govt_deposits: 1,
  cbn_imf_gold_tranche: 1, cbn_instruments_outstanding: 1, cbn_int_payments_total: 1,
  cbn_letters_of_credit: 1, cbn_other_assets: 1, cbn_other_deposits: 1,
  cbn_other_liabilities: 1, cbn_other_reserves: 1, cbn_other_securities: 1,
  cbn_rediscount_advances: 1, cbn_sdr_holdings: 1, cbn_total_assets: 1,
  cbn_total_capitalization: 1, cbn_total_deposits: 1, cbn_total_direct_remittances: 1,
  cbn_total_external_reserve: 1, cbn_total_liabilities: 1
};
function npeScale(id) {
  if (/^cbn_annual/.test(id)) return { mul: 1e6 };                               // Naira millions → base Naira
  if (NPE_NAIRA_THOUSANDS[id]) return { mul: 1e3 };                              // Naira thousands → base Naira (verified)
  if (id === 'currency_circulation_full' || id === 'currency_circulation') return { mul: 1e6 };
  return null;
}

// Base-Naira multiplier implied by a unit label (for correctly-labelled series).
function npeUnitMul(unit) {
  if (/thousand/i.test(unit)) return 1e3;
  if (/million/i.test(unit)) return 1e6;
  if (/billion/i.test(unit)) return 1e9;
  return 1;
}

function npeAbbrev(v) {
  var a = Math.abs(v);
  if (a >= 1e12) return (v / 1e12).toFixed(2) + 'T';
  if (a >= 1e9) return (v / 1e9).toFixed(2) + 'B';
  if (a >= 1e6) return (v / 1e6).toFixed(2) + 'M';
  if (a >= 1e3) return (v / 1e3).toFixed(1) + 'K';
  return String(Math.round(v * 100) / 100);
}

/* Scale/unit-aware value formatter for any indicator. Non-money units are
   handled first so an FX rate ("Naira per USD") is never treated as a
   scaled amount; money in Naira is converted to base Naira (via the id
   backstop or the unit label) and then abbreviated adaptively, which also
   fixes the old "Naira Thousands" branch that always forced trillions
   (#79/#111/#135). */
function npeFormat(v, id, unit) {
  if (v == null || !isFinite(v)) return '—';
  unit = unit || '';
  if (/percent|%/i.test(unit)) return v.toFixed(2) + '%';
  if (/naira per|ngn per|per (usd|gbp|eur|cny|chf|zar|aed|sar|sdr|cfa|waua)/i.test(unit)) return '₦' + v.toLocaleString('en-US', { maximumFractionDigits: 2 });
  if (/usd per barrel/i.test(unit)) return '$' + v.toFixed(2);
  if (/barrel/i.test(unit)) return npeAbbrev(v);
  if (/usd billion/i.test(unit)) return '$' + v.toFixed(2) + 'B';
  if (/^usd$/i.test(unit)) return '$' + npeAbbrev(v);
  if (/count/i.test(unit)) return Math.round(v).toLocaleString('en-US');
  if (/index/i.test(unit)) return v.toFixed(2);
  var sc = npeScale(id);
  if (sc || /naira|ngn/i.test(unit)) {
    var mul = sc ? sc.mul : npeUnitMul(unit);
    var scaled = v * mul;
    if (mul === 1 && Math.abs(scaled) < 1e6) return '₦' + scaled.toLocaleString('en-US', { maximumFractionDigits: 2 });
    return '₦' + npeAbbrev(scaled);
  }
  return npeAbbrev(v);
}
