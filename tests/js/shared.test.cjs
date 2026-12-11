// Regression tests for shared.js's display/stats logic (audit #110: "tests
// cover nothing that broke"). These load the real pure-function block out
// of project/frontend/shared.js itself (see load_shared.cjs) -- not a
// reimplementation -- so a future edit to shared.js is what these actually
// exercise. Run with: node --test tests/js/
const test = require('node:test');
const assert = require('node:assert/strict');
const { loadShared } = require('./load_shared.cjs');

const { npeScale, npeUnitMul, npeAbbrev, npeFormat, npeStats, npeExpectedLagDays, npeFreshness } = loadShared();

test('npeUnitMul reads the scale word out of a unit label', () => {
  assert.equal(npeUnitMul('Naira Thousands'), 1e3);
  assert.equal(npeUnitMul('Naira Millions'), 1e6);
  assert.equal(npeUnitMul('USD Billions'), 1e9);
  assert.equal(npeUnitMul('Percent'), 1);
  assert.equal(npeUnitMul(''), 1);
});

test('npeAbbrev picks the right magnitude suffix at each boundary', () => {
  assert.equal(npeAbbrev(999), '999');
  assert.equal(npeAbbrev(1500), '1.5K');
  assert.equal(npeAbbrev(2_500_000), '2.50M');
  assert.equal(npeAbbrev(3_100_000_000), '3.10B');
  assert.equal(npeAbbrev(4_200_000_000_000), '4.20T');
});

test('npeScale: the CBN balance-sheet ID backstop (audit #79/#111/#135)', () => {
  assert.deepEqual(npeScale('cbn_total_assets'), { mul: 1e3 });
  assert.deepEqual(npeScale('cbn_gold'), { mul: 1e3 });
  assert.deepEqual(npeScale('cbn_annual_whatever'), { mul: 1e6 });
  assert.deepEqual(npeScale('currency_circulation'), { mul: 1e6 });
  assert.equal(npeScale('mpr'), null);
  assert.equal(npeScale('not_a_real_id'), null);
});

test('npeFormat: a correctly-labelled Naira Thousands series scales via the unit string', () => {
  // A series not in the ID backstop but with the right unit label must
  // still land on the real-world magnitude (real CBN total assets are
  // tens of trillions of Naira, not tens of billions).
  assert.equal(npeFormat(81_000_000_000, 'some_other_cbn_series', 'Naira Thousands'), '₦81.00T');
});

test('npeFormat: the ID backstop covers the historical 1,000x bug (audit #79)', () => {
  // cbn_total_assets's real DB metadata used to mislabel this series as
  // plain "Naira" (no scale word at all) while it's actually stored in
  // thousands -- rendering 1,000x too small. The ID backstop in
  // NPE_NAIRA_THOUSANDS must still produce the real ~₦81T magnitude even
  // when the unit label itself is wrong.
  assert.equal(npeFormat(81_000_000_000, 'cbn_total_assets', 'Naira'), '₦81.00T');
});

test('npeFormat: non-money units are never treated as a scaled Naira amount', () => {
  assert.equal(npeFormat(23.456, 'mpr', 'Percent'), '23.46%');
  assert.equal(npeFormat(1500.4567, 'exchange_rate', 'Naira per USD'), '₦1,500.46');
  assert.equal(npeFormat(82.456, 'oil_price', 'USD per barrel'), '$82.46');
  assert.equal(npeFormat(1234.6, 'some_count', 'Count'), '1,235');
  assert.equal(npeFormat(101.236, 'some_index', 'Index'), '101.24');
  assert.equal(npeFormat(null, 'mpr', 'Percent'), '—');
});

test('npeStats: trend regresses on real elapsed days, not row index (audit #96)', () => {
  // Perfectly linear in real days (value = 10 + 2*days_since_first) but
  // irregularly spaced (gaps of 5, 1, 20 days) -- regressing on row index
  // instead of elapsed time could not recover this exactly, since the
  // index/day relationship itself isn't linear here.
  const series = [
    { obs_date: '2024-01-01', value: 10 },
    { obs_date: '2024-01-06', value: 20 },
    { obs_date: '2024-01-07', value: 22 },
    { obs_date: '2024-01-27', value: 62 },
  ];
  const s = npeStats(series);
  assert.ok(Math.abs(s.slope - 2) < 1e-9, `expected slope 2, got ${s.slope}`);
  assert.ok(Math.abs(s.intercept - 10) < 1e-9, `expected intercept 10, got ${s.intercept}`);
  assert.ok(Math.abs(s.trendCorr - 1) < 1e-9, `expected perfect trend correlation, got ${s.trendCorr}`);
});

test('npeStats: year-over-year uses the nearest observation within 7 days, not an exact date match (audit #99)', () => {
  const series = [
    { obs_date: '2024-06-01', value: 100 },   // 15 days from the 1yr-ago target -- too far
    { obs_date: '2024-06-20', value: 150 },   // 4 days from the target -- the real match
    { obs_date: '2025-06-10', value: 190 },
    { obs_date: '2025-06-16', value: 200 },   // latest; 1yr-ago target is 2024-06-16
  ];
  const s = npeStats(series);
  assert.equal(s.yoy.date, '2024-06-20');
  assert.equal(s.yoy.value, 50);
  assert.ok(Math.abs(s.yoy.pct - (50 / 150 * 100)) < 1e-9);
});

test('npeStats: no year-over-year match when nothing falls within 7 days', () => {
  const series = [
    { obs_date: '2024-01-01', value: 100 },
    { obs_date: '2025-06-16', value: 200 },
  ];
  const s = npeStats(series);
  assert.equal(s.yoy, null);
});

test('npeExpectedLagDays: known frequencies get a grace period, policy-decision and unrecognized frequencies get null', () => {
  assert.equal(npeExpectedLagDays('daily'), 2);
  assert.equal(npeExpectedLagDays('weekly'), 9);
  assert.equal(npeExpectedLagDays('monthly'), 45);
  assert.equal(npeExpectedLagDays('quarterly'), 120);
  assert.equal(npeExpectedLagDays('annual'), 400);
  assert.equal(npeExpectedLagDays('policy decision'), null);
  assert.equal(npeExpectedLagDays('made up frequency'), null);
});

test('npeFreshness: the exact gdp_growth case found live this session -- a quarterly series stuck 2 years behind is stale, not just "old"', () => {
  const f = npeFreshness('2024-12-31', 'quarterly', '2026-12-11');
  assert.equal(f.status, 'stale');
  assert.ok(f.daysSinceLatest > 700);
});

test('npeFreshness: cbn_crude_oil_price_daily (genuinely daily) a day old is fresh, a week old is stale', () => {
  assert.equal(npeFreshness('2026-12-10', 'daily', '2026-12-11').status, 'fresh');
  assert.equal(npeFreshness('2026-12-04', 'daily', '2026-12-11').status, 'stale');
});

test('npeFreshness: cbn_oil_domestic_production and cbn_usd_bdc_rate are monthly, not daily -- a few days old must not read as stale', () => {
  // Confirmed live this session: oil production/export volume and the BDC
  // parallel-market rate are monthly series, not daily movers. A monthly
  // series only 3 days past its last observation is completely normal.
  assert.equal(npeFreshness('2026-12-08', 'monthly', '2026-12-11').status, 'fresh');
});

test('npeFreshness: policy-decision series (mpr, NTB rates) are never flagged stale -- they update on MPC meetings, not a calendar', () => {
  const f = npeFreshness('2020-01-01', 'policy decision', '2026-12-11');
  assert.equal(f.status, 'unknown');
});

test('npeFreshness: a missing latest date is unknown, not silently treated as fresh', () => {
  assert.equal(npeFreshness(null, 'daily', '2026-12-11').status, 'unknown');
  assert.equal(npeFreshness(undefined, 'daily', '2026-12-11').status, 'unknown');
});
