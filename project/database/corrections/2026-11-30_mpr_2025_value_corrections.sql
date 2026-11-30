-- Correction: the 2025 "mpr" (CBN Monetary Policy Rate) series has WRONG
-- VALUES and one PHANTOM meeting. This is audit finding #14 -- distinct
-- from 2026-11-28_mpr_2024_placeholder_dates.sql, which fixed only 2024
-- *dates* and explicitly (and incorrectly) assumed the 2025 values were
-- already right. They are not. Verified live via the Open API
-- (/api/v1/interest-rate) on 2026-11-30; the homepage still shows 26.25%
-- as the "Nov 2025" headline rate, which is wrong.
--
-- NOT APPLIED by this script being present in the repo. Per CLAUDE.md Hard
-- Rule #1, no agent write ran against the live database. This is a
-- reviewable script for a human to run in the Supabase SQL Editor after
-- checking the citations below.
--
-- Ground truth -- the CBN held FIVE MPC meetings in 2025 (Feb, May, Jul,
-- Sep, Nov), per the CBN's own "Activities of the MPC in 2025" report.
-- There was NO March 2025 meeting, so the stored 2025-03-25 row is a
-- phantom. Correct 2025 path:
--   Feb (299th)  2025-02-19/20  -> 27.50  (retained)
--   May (300th)  2025-05-19/20  -> 27.50  (retained)
--   Jul (301st)  2025-07-21/22  -> 27.50  (retained)  Communique No. 158
--     https://www.cbn.gov.ng/Out/2025/CCD/MPC%20Communique%20No.%20158%20July%2022%202025.pdf
--   Sep (302nd)  2025-09-22/23  -> 27.00  (CUT -50bps) Communique No. 159
--     https://www.cbn.gov.ng/Out/2025/CCD/Final%20MPC%20Communique%20No.%20159%20September%2023%202025.pdf
--   Nov (303rd)  2025-11-24/25  -> 27.00  (retained)  Communique No. 160
--     https://www.cbn.gov.ng/Out/2025/CCD/MPC%20Communique%20No.%20160%20%20November%2025%202025.pdf
--
-- What is stored now (verified live 2026-11-30) vs. what it should be:
--   2025-02-19 = 27.50   OK (keep)   -- Feb/May values not independently
--   2025-03-25 = 27.50   PHANTOM -> delete   re-verified here; they match
--   2025-05-20 = 27.50   OK (keep)   the retained path and are unchanged.
--   2025-07-22 = 26.75   WRONG  -> 27.50
--   2025-09-23 = 26.75   WRONG  -> 27.00
--   2025-11-19 = 26.25   WRONG  -> 27.00, and date -> 2025-11-25 (meeting was 24-25 Nov)
--
-- Pre-flight checks to run (read-only) BEFORE applying, so the WHERE
-- clauses below match exactly what is live at apply time:
--   SELECT obs_date, value FROM observations
--    WHERE indicator_id = 'mpr' AND obs_date >= '2025-01-01' ORDER BY obs_date;
--   -- expect exactly: 2025-02-19=27.5, 2025-03-25=27.5, 2025-05-20=27.5,
--   --                 2025-07-22=26.75, 2025-09-23=26.75, 2025-11-19=26.25
--   -- If any row differs, STOP -- the data moved since 2026-11-30; re-check
--   -- against the communiques above before editing the WHERE clauses.

BEGIN;

-- 1) Phantom March 2025 meeting -- there was no MPC meeting in March 2025.
DELETE FROM observations
 WHERE indicator_id = 'mpr' AND obs_date = '2025-03-25' AND value = 27.5;

-- 2) July 2025 -- MPR retained at 27.50 (Communique No. 158), not 26.75.
UPDATE observations
   SET value = 27.5
 WHERE indicator_id = 'mpr' AND obs_date = '2025-07-22' AND value = 26.75;

-- 3) September 2025 -- MPR cut to 27.00 (Communique No. 159), not 26.75.
UPDATE observations
   SET value = 27.0
 WHERE indicator_id = 'mpr' AND obs_date = '2025-09-23' AND value = 26.75;

-- 4) November 2025 -- MPR retained at 27.00 (Communique No. 160); also fix
--    the date to the 2-day meeting (24-25 Nov), stored wrongly as the 19th.
UPDATE observations
   SET value = 27.0, obs_date = '2025-11-25'
 WHERE indicator_id = 'mpr' AND obs_date = '2025-11-19' AND value = 26.25;

-- Record each correction as a new append-only vintage row (never UPDATE/
-- DELETE observation_vintages -- see setup.sql LOCKDOWN). The phantom
-- deletion is recorded too, with value NULL-equivalent noted in the text.
INSERT INTO observation_vintages (indicator_id, obs_date, value, source, is_backfill, revision_note) VALUES
  ('mpr', '2025-07-22', 27.5, 'CBN', false, 'Corrected 26.75->27.50; MPR retained, CBN MPC Communique No. 158 (22 Jul 2025). Audit #14.'),
  ('mpr', '2025-09-23', 27.0, 'CBN', false, 'Corrected 26.75->27.00; MPR cut -50bps, CBN MPC Communique No. 159 (23 Sep 2025). Audit #14.'),
  ('mpr', '2025-11-25', 27.0, 'CBN', false, 'Corrected 26.25->27.00 and date 2025-11-19->2025-11-25; MPR retained, CBN MPC Communique No. 160 (25 Nov 2025). Audit #14.');

-- Review the row counts in the transaction output before COMMIT:
--   DELETE 1, UPDATE 1, UPDATE 1, UPDATE 1, INSERT 0 3
-- Any other counts mean the live data did not match -- ROLLBACK and recheck.
COMMIT;

-- Post-apply verification:
--   SELECT obs_date, value FROM observations
--    WHERE indicator_id = 'mpr' AND obs_date >= '2025-01-01' ORDER BY obs_date;
--   -- expect: 2025-02-19=27.5, 2025-05-20=27.5, 2025-07-22=27.5,
--   --         2025-09-23=27.0, 2025-11-25=27.0   (no 2025-03 row)

-- ------------------------------------------------------------------
-- SEPARATE, LOWER-CONFIDENCE ITEM -- review before running.
-- The 2023-09-01 = 18.75 "mpr" row looks like a phantom too: the CBN
-- DEFERRED its September 2023 MPC meeting (press release, 21 Sep 2023), so
-- no rate decision was taken that month. If you confirm no Sep 2023
-- decision exists, remove it:
--   -- DELETE FROM observations
--   --  WHERE indicator_id = 'mpr' AND obs_date = '2023-09-01' AND value = 18.75;
-- Left commented out because, unlike the 2025 items above, this one is a
-- judgement call about how your series represents "no meeting / rate held".
-- ------------------------------------------------------------------
