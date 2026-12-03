-- Correction: gdp_usd (Nominal GDP, current US$, billions) for 2020-2024 is
-- off by 25-45% against the World Bank's own data (audit #18). Fetched
-- directly from the World Bank API on 2026-12-03 (not a secondary
-- aggregator, not scraped from a news site):
--   https://api.worldbank.org/v2/country/NGA/indicator/NY.GDP.MKTP.CD?format=json
--   API's own "lastupdated" field: 2026-11-11
--
-- Nigeria's nominal GDP in USD is unusually sensitive to the World Bank's
-- periodic exchange-rate/national-accounts revisions, especially across
-- the 2023-2024 FX unification reform -- these are the Bank's CURRENT,
-- authoritative figures for the same years and the same indicator, not a
-- different concept or a rebasing (unlike #17/#19, this is a straight
-- value revision, no unit/basis change).
--
-- NOT APPLIED by living in the repo. Per CLAUDE.md Hard Rule #1, run this
-- yourself in the Supabase SQL Editor after review.
--
-- Pre-flight (read-only): confirm the rows still have the OLD values this
-- script keys off, so nothing unexpected is overwritten:
--   SELECT obs_date, value FROM observations
--    WHERE indicator_id = 'gdp_usd' ORDER BY obs_date;
--   -- expect: 2020-01-01=432.29, 2021-01-01=440.78, 2022-01-01=477.39,
--   --         2023-01-01=362.81, 2024-01-01=390.00
--   -- If any row differs, STOP -- the data moved since 2026-12-03;
--   -- re-fetch the World Bank API and recheck before editing the WHERE
--   -- clauses below.

BEGIN;

UPDATE observations SET value = 598.59 WHERE indicator_id = 'gdp_usd' AND obs_date = '2020-01-01' AND value = 432.29;
UPDATE observations SET value = 609.15 WHERE indicator_id = 'gdp_usd' AND obs_date = '2021-01-01' AND value = 440.78;
UPDATE observations SET value = 646.95 WHERE indicator_id = 'gdp_usd' AND obs_date = '2022-01-01' AND value = 477.39;
UPDATE observations SET value = 487.39 WHERE indicator_id = 'gdp_usd' AND obs_date = '2023-01-01' AND value = 362.81;
UPDATE observations SET value = 252.26 WHERE indicator_id = 'gdp_usd' AND obs_date = '2024-01-01' AND value = 390.00;

-- Record each correction as a new append-only vintage row (never UPDATE/
-- DELETE observation_vintages -- see setup.sql LOCKDOWN).
INSERT INTO observation_vintages (indicator_id, obs_date, value, source, is_backfill, revision_note) VALUES
  ('gdp_usd', '2020-01-01', 598.59, 'World Bank', false, 'Corrected 432.29->598.59; World Bank NY.GDP.MKTP.CD API, fetched 2026-12-03 (API lastupdated 2026-11-11). Audit #18.'),
  ('gdp_usd', '2021-01-01', 609.15, 'World Bank', false, 'Corrected 440.78->609.15; World Bank NY.GDP.MKTP.CD API, fetched 2026-12-03 (API lastupdated 2026-11-11). Audit #18.'),
  ('gdp_usd', '2022-01-01', 646.95, 'World Bank', false, 'Corrected 477.39->646.95; World Bank NY.GDP.MKTP.CD API, fetched 2026-12-03 (API lastupdated 2026-11-11). Audit #18.'),
  ('gdp_usd', '2023-01-01', 487.39, 'World Bank', false, 'Corrected 362.81->487.39; World Bank NY.GDP.MKTP.CD API, fetched 2026-12-03 (API lastupdated 2026-11-11). Audit #18.'),
  ('gdp_usd', '2024-01-01', 252.26, 'World Bank', false, 'Corrected 390.00->252.26; World Bank NY.GDP.MKTP.CD API, fetched 2026-12-03 (API lastupdated 2026-11-11). Audit #18.');

-- Review the row counts in the transaction output before COMMIT:
--   UPDATE 1 (x5), INSERT 0 5
-- Any other counts mean the live data did not match -- ROLLBACK and
-- recheck before COMMIT.
COMMIT;

-- Post-apply verification:
--   SELECT obs_date, value FROM observations
--    WHERE indicator_id = 'gdp_usd' ORDER BY obs_date;
--   -- expect: 2020-01-01=598.59, 2021-01-01=609.15, 2022-01-01=646.95,
--   --         2023-01-01=487.39, 2024-01-01=252.26
