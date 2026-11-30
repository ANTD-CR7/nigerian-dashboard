-- Correction: CBN balance-sheet indicator UNIT labels (audit #79/#111/#135).
-- The DB labels ~34 CBN series with a wrong or scale-less unit ('Naira',
-- 'NGN', or 'NGN Thousands'), so the dashboard rendered balance-sheet
-- values 1000x too small and the annual series with the wrong scale. These
-- targets match main.py's curated INDICATORS units (the API already serves
-- them) and were magnitude-checked against real CBN balance-sheet figures
-- on 2026-11-30. UPDATE only -- no values change, only the unit label.
--
-- NOT APPLIED by living in the repo. Per CLAUDE.md Hard Rule #1, run this
-- yourself in the Supabase SQL Editor after review. The frontend also carries
-- an id-based backstop (shared.js NPE_NAIRA_THOUSANDS) so these render
-- correctly even before this runs; this makes the metadata itself correct.
--
-- Pre-flight (read-only): confirm the rows still have the OLD labels this
-- script keys off, so nothing unexpected is overwritten:
--   SELECT unit, count(*) FROM indicators WHERE id LIKE 'cbn\_%' GROUP BY unit;

BEGIN;

-- (1) Monthly balance-sheet lines stored in Naira THOUSANDS, mislabelled
--     'Naira' or 'NGN'. 23 rows.
UPDATE indicators SET unit = 'Naira Thousands'
 WHERE id IN (
    'cbn_bankers_deposits',
    'cbn_capital_subscribed',
    'cbn_convertible_currencies',
    'cbn_currency_issued',
    'cbn_fed_govt_securities',
    'cbn_fixed_assets',
    'cbn_general_reserves',
    'cbn_gold',
    'cbn_govt_deposits',
    'cbn_imf_gold_tranche',
    'cbn_instruments_outstanding',
    'cbn_other_assets',
    'cbn_other_deposits',
    'cbn_other_liabilities',
    'cbn_other_reserves',
    'cbn_other_securities',
    'cbn_rediscount_advances',
    'cbn_sdr_holdings',
    'cbn_total_assets',
    'cbn_total_capitalization',
    'cbn_total_deposits',
    'cbn_total_external_reserve',
    'cbn_total_liabilities'
 ) AND unit IN ('Naira','NGN');

-- (2) Annual financial-statement lines stored in Naira MILLIONS, mislabelled
--     'NGN Thousands'. 5 rows. (Magnitude-checked: e.g. cbn_annual_total_assets
--     ~100,000 -> x1e6 = ~₦100bn for 2012, matching the CBN annual report.)
UPDATE indicators SET unit = 'Naira Millions'
 WHERE id IN (
    'cbn_annual_cin_c',
    'cbn_annual_ext_reserve',
    'cbn_annual_surplus',
    'cbn_annual_total_assets',
    'cbn_annual_total_income'
 ) AND unit = 'NGN Thousands';

-- (3) FX rates mislabelled 'NGN' (they are rates ~₦1,500, NOT scaled amounts).
UPDATE indicators SET unit = 'Naira per USD' WHERE id = 'cbn_usd_bdc_rate' AND unit = 'NGN';
UPDATE indicators SET unit = 'Naira per USD' WHERE id = 'cbn_usd_ifem_rate' AND unit = 'NGN';
UPDATE indicators SET unit = 'Naira per USD' WHERE id = 'cbn_usd_wdas_rate' AND unit = 'NGN';
UPDATE indicators SET unit = 'Naira per GBP' WHERE id = 'cbn_gbp_monthly_avg' AND unit = 'NGN';
UPDATE indicators SET unit = 'Naira per EUR' WHERE id = 'cbn_eur_monthly_avg' AND unit = 'NGN';
UPDATE indicators SET unit = 'Naira per CFA' WHERE id = 'cbn_cfa_monthly_avg' AND unit = 'NGN';

-- Expect: UPDATE 23, UPDATE 5, then six UPDATE 1s. Any other counts mean the
-- live labels differ from 2026-11-30 -- ROLLBACK and recheck before COMMIT.
COMMIT;

-- Post-apply check (expect only scaled/rate units for cbn_ money series):
--   SELECT unit, count(*) FROM indicators WHERE id LIKE 'cbn\_%' GROUP BY unit ORDER BY 1;
