-- Correction: 2 "mpr" (CBN Monetary Policy Rate) rows are exact duplicates
-- of a correctly-dated row already in the table -- same value, two
-- different obs_dates for the same real MPC decision. Audit finding #81
-- ("MPR uses 3 date conventions; May 2020 duplicated").
--
-- NOT APPLIED by this script being present in the repo. Per CLAUDE.md
-- Hard Rule #1, no agent write/update ran against the live database --
-- this is a reviewable script for a human to run in the Supabase SQL
-- Editor after checking the citations below.
--
-- Root cause (documented in collectors/cbn_discount_window.py's own
-- comment, lines 16-19): that connector backfills "mpr" from CBN's
-- GetAllDiscountRates feed (coverage 2007-2020) with the REAL MPC meeting
-- date, but an older, cruder "first of month" placeholder convention from
-- the original one-time ETL was already in the table for the same two
-- 2020 decisions and was never removed -- the connector's own comment
-- notes "no date collision" (true: different obs_dates can't collide on
-- the primary key) but did not dedupe the now-redundant placeholder.
--
-- Sources (CBN's own communiques, cross-checked against independent news
-- coverage; values below already match what is stored -- verified, not
-- re-guessed; only the placeholder duplicate is being removed):
--   271st meeting, 23-24 Jan 2020, MPR retained at 13.5%
--     (Communique No. 128; rescheduled from 20-21 Jan; already correctly
--     stored as 2020-01-24 by the live connector)
--     https://www.cbn.gov.ng/Out/2020/MPD/Central Bank of Nigeria Communique No. 128 of the Monetary Policy Committee Meeting held on Thursday 23rd and Friday 24th  January, 2020.pdf
--   272nd meeting, 28 May 2020, MPR cut to 12.5%
--     (already correctly stored as 2020-05-28 by the live connector, and
--     cross-checked against the pre-existing placeholder value by the
--     connector's own comment before this file was written)
--
-- Pre-flight checks run (read-only) before writing this script:
--   * SELECT obs_date, value FROM observations WHERE indicator_id = 'mpr'
--     AND obs_date IN ('2020-01-01','2020-01-24','2020-05-01','2020-05-28')
--     -> confirmed all 4 rows exist, and each placeholder/real pair has
--     an IDENTICAL value (13.5000 / 13.5000, 12.5000 / 12.5000).
--   * This script only DELETEs the placeholder row in each pair; the
--     correctly-dated row is untouched. No value is corrected or guessed.
--
-- Known gap NOT fixed here (flagged for a future pass, not guessed): 11
-- more "first of month" placeholder mpr rows remain with no live-dated
-- counterpart yet (2020-09-01, 2021-11-01, 2022-05-01, 2022-07-01,
-- 2022-09-01, 2022-11-01, 2023-01-01, 2023-03-01, 2023-05-01, 2023-07-01,
-- 2023-09-01), because CBNDiscountWindowConnector's source feed only
-- covers 2007-2020. Partial research this session found likely real
-- dates for several of these (e.g. 2022-09 -> 26-27 Sep, Communique No.
-- 144; 2022-11 -> 21-22 Nov, Communique No. 145/288th meeting) but the
-- September 2023 meeting was reported deferred/postponed by CBN itself,
-- so its real outcome date is genuinely unclear from secondary sources
-- and is not safe to correct without the primary communique in hand --
-- left as-is rather than guessed.

BEGIN;

DELETE FROM observations
 WHERE indicator_id = 'mpr' AND obs_date = '2020-01-01' AND value = 13.5;

DELETE FROM observations
 WHERE indicator_id = 'mpr' AND obs_date = '2020-05-01' AND value = 12.5;

-- observation_vintages is append-only by design (never UPDATE/DELETE it --
-- see project/database/setup.sql's LOCKDOWN section). Record the removal
-- as a new vintage row citing the correctly-dated row it was redundant
-- with, rather than silently erasing the history of the placeholder.
INSERT INTO observation_vintages (indicator_id, obs_date, value, source, is_backfill, revision_note) VALUES
  ('mpr', '2020-01-01', 13.5, 'CBN', true, 'Removed as a duplicate of the correctly-dated 2020-01-24 row (271st MPC meeting, Communique No. 128, 23-24 Jan 2020); same value, placeholder date only.'),
  ('mpr', '2020-05-01', 12.5, 'CBN', true, 'Removed as a duplicate of the correctly-dated 2020-05-28 row (272nd MPC meeting); same value, placeholder date only.');

COMMIT;

-- Verification query to run after COMMIT:
-- SELECT obs_date, value FROM observations WHERE indicator_id = 'mpr' AND obs_date BETWEEN '2020-01-01' AND '2020-12-31' ORDER BY obs_date;
-- Expect exactly: 2020-01-24 (13.5), 2020-03-24 (13.5), 2020-05-28 (12.5), 2020-09-01 (11.5) --
-- no row left at 2020-01-01 or 2020-05-01.
