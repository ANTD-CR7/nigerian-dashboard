-- Standardise GDP date conventions on quarter-end/annual-Dec31 (audit #84).
--
-- Every gdp_* indicator on the platform dates its quarterly rows at the
-- quarter's LAST day (2024-03-31, not 2024-01-01) and its annual rows at
-- Dec-31 -- except one family: gdp_cp_* (62 ids, the Nominal GDP
-- connector), gdp_growth, and gdp_usd, which used quarter-START/Jan-1.
-- Confirmed live (2026-12-10): every gdp_cp_* id's quarterly rows are
-- 100% one convention or the other, never mixed within an id -- this is
-- two internally-consistent families disagreeing with each other, not
-- random noise. collectors/cbn_nominal_gdp.py, collectors/nbs_gdp_growth.py
-- and collectors/world_bank.py's gdp_usd re-yield were fixed in the same
-- change that adds this script to use quarter-end/Dec-31 going forward;
-- this is the one-time rewrite of the rows they already wrote under the
-- old convention. World Bank's wb_gdp_usd/wb_gdp_growth (and its other 5
-- wb_ indicators) are deliberately NOT touched -- Jan-1 is their own
-- internally-consistent, source-wide convention, not part of this
-- inconsistency.
--
-- No values change, only the obs_date key. This is a pure rename, not a
-- correction to any figure (CLAUDE.md hard rule #2 doesn't apply -- the
-- number recorded for "Q1 2024" is unchanged; only which calendar date
-- represents "Q1 2024" changes, to match every other gdp_* series).
--
-- Distinguishing a true quarter-1 row from an annual row (both land on
-- the old convention's Jan-1 for the same id+year) isn't possible from
-- month alone: confirmed live, these ids never store both an Annual row
-- and a Q1 row for the same year (the connectors already guard against
-- that collision), so a Jan-1 row is Annual only if no Q2/Q3/Q4 sibling
-- (month 4/7/10) exists for that same indicator_id+year; otherwise it's
-- a real Q1 row. gdp_usd has no quarterly rows at all, so every one of
-- its rows satisfies "no sibling" and maps to Dec-31, as intended.
--
-- Checked for collisions before writing this (2026-12-10): no two old
-- dates under the same indicator_id ever map to the same new date, and
-- these ids are exclusively written by the three connectors named above,
-- so no new-date collision with an untouched id is possible either.
--
-- NOT APPLIED by living in the repo. Per CLAUDE.md hard rule #1, run this
-- yourself in the Supabase SQL Editor after review.
--
-- Pre-flight (read-only): confirm the row counts still roughly match what
-- this script assumes, and that there are still no mapping collisions:
--   SELECT count(*) FROM observations WHERE indicator_id LIKE 'gdp_cp\_%' OR indicator_id IN ('gdp_growth','gdp_usd');
--   -- expect ~5,092
--   SELECT count(*) FROM observation_vintages WHERE indicator_id LIKE 'gdp_cp\_%' OR indicator_id IN ('gdp_growth','gdp_usd');
--   -- expect ~5,102
--   WITH remap AS (
--     SELECT indicator_id, obs_date AS old_date,
--       CASE WHEN extract(month from obs_date) = 1
--              AND NOT EXISTS (
--                SELECT 1 FROM observations o2
--                WHERE o2.indicator_id = o.indicator_id
--                  AND extract(year from o2.obs_date) = extract(year from o.obs_date)
--                  AND extract(month from o2.obs_date) IN (4,7,10)
--              )
--            THEN make_date(extract(year from obs_date)::int, 12, 31)
--            ELSE (date_trunc('quarter', obs_date) + interval '3 months - 1 day')::date
--       END AS new_date
--     FROM observations o
--     WHERE indicator_id LIKE 'gdp_cp\_%' OR indicator_id IN ('gdp_growth','gdp_usd')
--   )
--   SELECT indicator_id, new_date, count(*) FROM remap GROUP BY indicator_id, new_date HAVING count(*) > 1;
--   -- expect 0 rows (no collisions) -- if this returns anything, STOP and investigate

BEGIN;

CREATE TEMP TABLE gdp_date_remap AS
SELECT indicator_id, obs_date AS old_date,
  CASE WHEN extract(month from obs_date) = 1
         AND NOT EXISTS (
           SELECT 1 FROM observations o2
           WHERE o2.indicator_id = o.indicator_id
             AND extract(year from o2.obs_date) = extract(year from o.obs_date)
             AND extract(month from o2.obs_date) IN (4,7,10)
         )
       THEN make_date(extract(year from obs_date)::int, 12, 31)
       ELSE (date_trunc('quarter', obs_date) + interval '3 months - 1 day')::date
  END AS new_date
FROM observations o
WHERE indicator_id LIKE 'gdp_cp\_%' OR indicator_id IN ('gdp_growth', 'gdp_usd');

UPDATE observations o
SET obs_date = m.new_date
FROM gdp_date_remap m
WHERE o.indicator_id = m.indicator_id AND o.obs_date = m.old_date;

UPDATE observation_vintages v
SET obs_date = m.new_date
FROM gdp_date_remap m
WHERE v.indicator_id = m.indicator_id AND v.obs_date = m.old_date;

DROP TABLE gdp_date_remap;

-- Expect roughly UPDATE 5092 (observations) then UPDATE 5102
-- (observation_vintages), or more of each if more rows landed since
-- 2026-12-10. A wildly different count, or an error (e.g. a unique
-- constraint violation on observations), means live data has changed
-- shape since this was written -- ROLLBACK and recheck before COMMIT.
COMMIT;

-- Post-apply check (expect 0 rows -- every remaining gdp_cp_%/gdp_growth/
-- gdp_usd row should now land on a quarter-end or Dec-31 date, same as
-- every other gdp_* series):
--   SELECT indicator_id, obs_date FROM observations
--   WHERE (indicator_id LIKE 'gdp_cp\_%' OR indicator_id IN ('gdp_growth','gdp_usd'))
--     AND obs_date <> (date_trunc('quarter', obs_date) + interval '3 months - 1 day')::date
--     AND obs_date <> make_date(extract(year from obs_date)::int, 12, 31);
