-- Correction: the "mpr" (CBN Monetary Policy Rate) row dated 2023-09-01 is
-- a phantom entry -- no CBN MPC meeting was ever held in September 2023.
-- Audit finding #80 ("MPR history includes a Sep 2023 meeting that never
-- happened"), left unresolved by the 2026-12-07 placeholder-dedup pass
-- (that script explicitly flagged this date as "genuinely unclear from
-- secondary sources and not safe to correct without the primary communique
-- in hand" -- this is that follow-up, now with the primary source found).
--
-- NOT APPLIED by this script being present in the repo. Per CLAUDE.md
-- Hard Rule #1, no agent write/update ran against the live database --
-- this is a reviewable script for a human to run in the Supabase SQL
-- Editor after checking the citations below.
--
-- Primary sources (CBN's own site, both confirmed live 2026-12-09):
--   * "Press Release on MPC Postponement"
--     https://www.cbn.gov.ng/Out/2023/CCD/Press Release on MPC Postponement.pdf
--     -- CBN's own notice that the scheduled September 2023 MPC meeting
--     was deferred.
--   * CBN's own MPC communique numbering confirms no meeting ever took its
--     place: Communique No. 149 (292nd meeting, 24-25 Jul 2023) is
--     immediately followed by Communique No. 150 (293rd meeting, 26-27 Feb
--     2024) -- no communique or meeting number exists for September 2023.
--     https://www.cbn.gov.ng/Out/2023/CCD/COMMUNIQUE No. 149 of the 292nd MPC Meeting held on - 24 - 25 July 2023.pdf
--     https://regalert.today/document/927b12d0-c7aa-434f-b1ab-036d5c6f8805/text (293rd meeting, CBN/MPC/COM/150/293)
--
-- Pre-flight check run (read-only) before writing this script:
--   SELECT obs_date, value FROM observations WHERE indicator_id = 'mpr'
--     AND obs_date BETWEEN '2023-01-01' AND '2023-12-31' ORDER BY obs_date;
--   -> confirmed live: 2023-01-01 (17.50), 2023-03-01 (18.00),
--      2023-05-01 (18.50), 2023-07-01 (18.75), 2023-09-01 (18.75).
--   The 2023-09-01 row carries the identical value to 2023-07-01's real
--   292nd-meeting decision (18.75) -- consistent with the same "carried
--   forward placeholder" artifact pattern already documented and removed
--   for 2020 in the prior correction, not a second, independently-sourced
--   decision. There is no later real MPC date to re-date this row to: the
--   next real meeting (293rd) was not until 26-27 Feb 2024, five months
--   later, and is a separate decision (22.75%) already correctly stored at
--   its own date. The only correct fix is removal, not a date correction.
--
-- Known gap NOT fixed here (flagged for a future pass, not guessed): the
-- other 10 "first of month" placeholder mpr rows noted in the 2026-12-07
-- correction (2021-11-01, 2022-05-01, 2022-07-01, 2022-09-01, 2022-11-01,
-- 2023-01-01, 2023-03-01, 2023-05-01, 2023-07-01) still lack a confirmed
-- primary-source real-meeting date to dedupe against and are left as-is.

BEGIN;

DELETE FROM observations
 WHERE indicator_id = 'mpr' AND obs_date = '2023-09-01' AND value = 18.75;

-- observation_vintages is append-only by design (never UPDATE/DELETE it --
-- see project/database/setup.sql's LOCKDOWN section). Record the removal
-- as a new vintage row citing why, rather than silently erasing the
-- history of the phantom entry.
INSERT INTO observation_vintages (indicator_id, obs_date, value, source, is_backfill, revision_note) VALUES
  ('mpr', '2023-09-01', 18.75, 'CBN', true, 'Removed: no CBN MPC meeting was held in September 2023 (CBN Press Release on MPC Postponement; communique numbering skips directly from the 292nd meeting, 24-25 Jul 2023, to the 293rd, 26-27 Feb 2024). This row carried the prior real decision''s value forward as a placeholder artifact, not an independently-sourced MPC outcome.');

COMMIT;

-- Verification query to run after COMMIT:
-- SELECT obs_date, value FROM observations WHERE indicator_id = 'mpr' AND obs_date BETWEEN '2023-01-01' AND '2024-03-31' ORDER BY obs_date;
-- Expect: 2023-01-01 (17.50), 2023-03-01 (18.00), 2023-05-01 (18.50),
-- 2023-07-01 (18.75), then next row 2024-02-27 (22.75) -- no row left at
-- 2023-09-01.
