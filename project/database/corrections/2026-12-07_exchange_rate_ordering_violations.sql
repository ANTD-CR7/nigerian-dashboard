-- Audit #116/#130: buying <= central <= selling is violated on dozens of
-- dates across nearly every CBN exchange-rate currency, not just the "9
-- SDR dates" the audit text names -- confirmed live, 2026-12-07.
--
-- NOT APPLIED by this script being present in the repo. Per CLAUDE.md Hard
-- Rule #1, no agent write ran against the live database. This is a
-- reviewable script for a human to run in the Supabase SQL Editor.
--
-- Verified these are genuine CBN source-data errors, not an NPEDATA ETL
-- bug: fetched the live feed this connector reads
-- (https://www.cbn.gov.ng/api/GetAllExchangeRates) directly and confirmed
-- several of the violating rows byte-for-byte, e.g.:
--   SDR  2022-02-11: buyingrate=5843.8960 centralrate=584.5980 sellingrate=585.2999
--   USD  2003-12-09: buyingrate=136.3000  centralrate=1376.8000 sellingrate=137.3000
--   JPY  2012-09-27: buyingrate=19920.0000 centralrate=1.9985   sellingrate=2.0049
-- Each is a one-digit decimal-point/magnitude slip on exactly one of the
-- three legs -- the live CBN API still returns these exact broken values
-- today, so it is not a transient glitch that will self-correct.
--
-- Per CLAUDE.md Hard Rule #2, these are NOT "repaired" with an invented
-- replacement value -- there is no independently-verified correct figure
-- for e.g. "USD central rate on 2003-12-09" available here. Instead this
-- DROPS the triple of rows (buying, central, selling) for each violating
-- (currency, date), the same precedent already used in this repo for
-- CBN interbank rows (commit 0e506ab, "Drop CBN interbank rows where
-- weightedaverage contradicts CBN's own range") -- removing a row that
-- provably contradicts itself is not the same as asserting a new value.
--
-- Pre-flight check (read-only) -- run this FIRST and compare the count
-- and sample rows against what's below before applying anything:
--
--   WITH cur AS (SELECT unnest(ARRAY['aed','cfa','chf','cny','dkk','eur',
--                'gbp','jpy','sar','sdr','usd','waua','zar']) AS code)
--   SELECT cur.code, b.obs_date, b.value AS buy, c.value AS central, s.value AS sell
--   FROM cur
--   JOIN observations b ON b.indicator_id = cur.code || '_buying'
--   JOIN observations c ON c.indicator_id = cur.code || '_central' AND c.obs_date = b.obs_date
--   JOIN observations s ON s.indicator_id = cur.code || '_selling' AND s.obs_date = b.obs_date
--   WHERE NOT (b.value <= c.value AND c.value <= s.value)
--   ORDER BY cur.code, b.obs_date;
--
-- Expect 78 (currency, date) triples, 234 rows total once the DELETE
-- below removes all 3 legs for each. If the count is wildly different
-- from what you see above, STOP -- the live data moved since 2026-12-07;
-- re-derive this script from a fresh pre-flight run rather than trusting
-- the numbers already baked into this comment.

BEGIN;

WITH cur AS (
  SELECT unnest(ARRAY['aed','cfa','chf','cny','dkk','eur','gbp','jpy',
                       'sar','sdr','usd','waua','zar']) AS code
),
bad AS (
  SELECT cur.code, b.obs_date
  FROM cur
  JOIN observations b ON b.indicator_id = cur.code || '_buying'
  JOIN observations c ON c.indicator_id = cur.code || '_central' AND c.obs_date = b.obs_date
  JOIN observations s ON s.indicator_id = cur.code || '_selling' AND s.obs_date = b.obs_date
  WHERE NOT (b.value <= c.value AND c.value <= s.value)
)
DELETE FROM observations o
USING bad
WHERE o.obs_date = bad.obs_date
  AND o.indicator_id IN (bad.code || '_buying', bad.code || '_central', bad.code || '_selling');

-- Review the row count before COMMIT -- expect DELETE 234 (78 triples x 3
-- legs each). A wildly different count means something other than the
-- rows you reviewed got touched -- ROLLBACK and investigate.
COMMIT;

-- Post-apply verification -- re-run the pre-flight query above; expect 0 rows.
--
-- This is a DELETE, not a value substitution: observation_vintages (the
-- append-only ledger) is untouched, so the history of what was once
-- stored is preserved there even though the live `observations` row is
-- gone. No INSERT into observation_vintages is needed for a removal.
--
-- Follow-up (not done here, flagged for a future pass): add a buy<=
-- central<=sell cross-field check to the ingestion path so a document
-- containing this exact error pattern is caught going forward instead of
-- landing silently -- validation.py currently only checks a single
-- series' own values (range/scale/jump), not relationships between three
-- different indicator_ids at the same date, which is a different kind of
-- check than anything it does today.
