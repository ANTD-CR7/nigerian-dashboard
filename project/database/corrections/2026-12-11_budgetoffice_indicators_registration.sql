-- Register the 2 Budget Office of the Federation indicators.
-- collectors/budget_office.py (and its DEFAULT_CONNECTORS registration in
-- collectors/runner.py) have been live on main for a while and the
-- scheduled collector has been trying to write both ids on every run --
-- but neither was ever actually added as a row in the live `indicators`
-- table, so every write attempt fails observation_vintages' foreign key
-- constraint. Confirmed via collect.yml run 48644756968 (2026-12-10):
--   "APIError: {'message': 'insert or update on table \"observation_vintages\"
--   violates foreign key constraint \"observation_vintages_indicator_id_fkey\"',
--   'code': '23503', 'details': 'Key (indicator_id)=(budgetoffice_fiscal_deficit_actual)
--   is not present in table \"indicators\".'}"
-- and confirmed read-only (SELECT * FROM indicators WHERE id LIKE '%budget%'
-- returned zero rows) before writing this file.
--
-- indicators_config.py already has both ids with matching name/unit/source
-- (it was added separately from this registration step, which is why the
-- connector and its metadata exist in code but the DB itself was never
-- updated) -- this file just makes the live `indicators` table match what
-- the code has already assumed exists.
--
-- NOT APPLIED by living in the repo. Per CLAUDE.md Hard Rule #1, run this
-- yourself in the Supabase SQL Editor after review.
--
-- Pre-flight (read-only): confirm these rows genuinely don't exist yet:
--   SELECT * FROM indicators WHERE id IN ('budgetoffice_revenue_actual', 'budgetoffice_fiscal_deficit_actual');
-- (expect 0 rows -- if this already returns rows, STOP, something else
-- registered them since this file was written; do not run the INSERT below.)

BEGIN;

INSERT INTO indicators (id, name, unit, description, source, concept) VALUES
  ('budgetoffice_revenue_actual',
   'FGN Revenue Actual (Budget Office)',
   'Naira Billions',
   'From the Budget Office of the Federation''s quarterly Budget Implementation Report (Table 3.9); the current-quarter actual value for the first lettered revenue row.',
   'Budget Office',
   NULL),
  ('budgetoffice_fiscal_deficit_actual',
   'FGN Fiscal Deficit Actual (Budget Office)',
   'Naira Billions',
   'From the Budget Office of the Federation''s quarterly Budget Implementation Report (Table 3.9); the current-quarter actual value for the row whose label mentions "deficit".',
   'Budget Office',
   NULL)
ON CONFLICT (id) DO NOTHING;

-- Expect: INSERT 0 2 (or INSERT 0 0 if ON CONFLICT skipped both because they
-- already exist -- re-run the pre-flight SELECT above to confirm which).
COMMIT;

-- Post-apply check:
--   SELECT * FROM indicators WHERE id IN ('budgetoffice_revenue_actual', 'budgetoffice_fiscal_deficit_actual');
-- Then re-run (or wait for the next scheduled) collect.yml so the backed-up
-- budget_office observations from prior failed runs actually get written.
