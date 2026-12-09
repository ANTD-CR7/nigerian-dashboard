-- Correction: 5 "gdp_usd" rows are labelled source='WB', every other World
-- Bank-sourced row (via collectors/world_bank.py) is labelled 'World Bank'
-- (audit #24). UPDATE only -- no values change, only the source label.
--
-- NOT APPLIED by living in the repo. Per CLAUDE.md Hard Rule #1, run this
-- yourself in the Supabase SQL Editor after review.
--
-- Pre-flight (read-only): confirm the rows still have the OLD label this
-- script keys off, so nothing unexpected is overwritten:
--   SELECT indicator_id, obs_date, value, source FROM observations
--    WHERE source = 'WB' ORDER BY indicator_id, obs_date;
--   -- expect exactly 5 rows: gdp_usd 2020-01-01..2024-01-01,
--   --   432.29 / 440.78 / 477.39 / 362.81 / 390.00

BEGIN;

UPDATE observations SET source = 'World Bank' WHERE source = 'WB';

-- Expect: UPDATE 5. Any other count means the live data differs from what
-- this script assumes -- ROLLBACK and recheck before COMMIT.
COMMIT;

-- Post-apply check (expect zero rows):
--   SELECT count(*) FROM observations WHERE source = 'WB';
