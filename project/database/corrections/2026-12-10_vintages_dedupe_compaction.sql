-- Compact observation_vintages: delete redundant exact-duplicate vintage
-- rows (audit #108).
--
-- The live DB is 441 MB against Supabase's 500 MB free-tier cap;
-- observation_vintages alone is 329 MB / 2,037,671 rows. Confirmed live
-- (2026-12-10): 1,678,723 of those rows (82.4%) are byte-identical repeats
-- of the immediately preceding vintage for the same (indicator_id,
-- obs_date) -- i.e. the same number recorded again, not a real revision.
--
-- Root cause (fixed separately, in code, by this same change -- see
-- collectors/runner.py's new _value_changed()): the #29/#122
-- incremental-write guard compared raw Python floats, so a value
-- round-tripping through a connector's own parsing (an xlsx cell, a
-- computed float) typically wasn't bit-identical to the already-rounded
-- value PostgREST returned -- 143.0053 vs 143.00529999999998, say -- so
-- the guard called it "changed" and wrote a fresh, functionally identical
-- vintage row. This was confirmed still happening as recently as
-- 2026-12-09, after #122 originally "fixed" this. That code fix stops the
-- bleeding going forward; this script is the one-time cleanup of the
-- ~1.68M rows it already wrote.
--
-- This is deletion of an append-only, by-design-irreversible table (per
-- CLAUDE.md hard rule #1) -- explicitly reviewed and requested by the
-- repo owner (not something run automatically). No real information is
-- lost: every row kept is either the first-ever vintage for its
-- (indicator_id, obs_date), or an actual change from the value before it.
-- Nothing here touches the `observations` table (today's values), only
-- the historical vintage log.
--
-- NOT APPLIED by living in the repo. Per CLAUDE.md hard rule #1, run this
-- yourself in the Supabase SQL Editor after review.
--
-- Pre-flight (read-only): confirm the row counts still roughly match what
-- this script assumes before running the delete:
--   SELECT count(*) FROM observation_vintages;  -- expect ~2,037,671+
--   WITH ranked AS (
--     SELECT id, indicator_id, obs_date, value,
--            lag(value) OVER (PARTITION BY indicator_id, obs_date ORDER BY recorded_at, id) AS prev_value
--     FROM observation_vintages
--   )
--   SELECT count(*) FROM ranked WHERE prev_value IS NOT NULL AND value = prev_value;
--   -- expect ~1,678,723+ (grows a little if more duplicates landed since 2026-12-10)

BEGIN;

WITH ranked AS (
  SELECT id, value,
         lag(value) OVER (PARTITION BY indicator_id, obs_date ORDER BY recorded_at, id) AS prev_value
  FROM observation_vintages
)
DELETE FROM observation_vintages v
USING ranked r
WHERE v.id = r.id
  AND r.prev_value IS NOT NULL
  AND r.value = r.prev_value;

-- Expect roughly DELETE 1678723 (or more, per the pre-flight note above).
-- A wildly different count means live data has changed shape since
-- 2026-12-10 -- ROLLBACK and recheck before COMMIT.
COMMIT;

-- DELETE alone doesn't shrink the table on disk. Run this separately
-- afterward (VACUUM FULL cannot run inside a transaction block, and takes
-- a brief exclusive lock on the table):
--   VACUUM (FULL, ANALYZE) observation_vintages;

-- Post-apply check (expect ~358,948 rows remaining, ~58 MB):
--   SELECT count(*), pg_size_pretty(pg_total_relation_size('observation_vintages')) FROM observation_vintages;
