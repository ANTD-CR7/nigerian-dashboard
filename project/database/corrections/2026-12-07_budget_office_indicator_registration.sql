-- Register the 2 new Budget Office of the Federation indicators so the
-- new collectors/budget_office.py connector can write observations for
-- them. observations.indicator_id has a FK to indicators(id) (setup.sql),
-- so these rows must exist before any observation row for them can be
-- inserted -- same prerequisite already satisfied live for every dmo_* and
-- fmdq_* id from this session's earlier DMO/FMDQ connector work.
--
-- NOT APPLIED by this script being present in the repo. Per CLAUDE.md Hard
-- Rule #1, no agent write ran against the live database. This is a
-- reviewable script for a human to run in the Supabase SQL Editor.
--
-- Source: Budget Office of the Federation (budgetoffice.gov.ng), Quarterly
-- Budget Implementation Reports, Table 3.9 "FGN Budget Expenditure and
-- Fiscal Account" -- confirmed present with this exact title in samples
-- from 2018, 2021 and 2026, each giving the current-quarter actual value
-- for Revenue (S/No == "A") and Fiscal Deficit (row label contains
-- "deficit"). See collectors/budget_office.py's module docstring for the
-- full investigation (table-page discovery, row-label drift across years,
-- the confirmed silent-truncation failure mode on this server).
--
-- No data_sources row is added for "Budget Office": neither DMO nor FMDQ
-- got one either (checked live, 2026-12-07) -- indicators.source has no FK
-- to data_sources.code, so it's not required.
--
-- Pre-flight check (read-only) -- confirm these ids don't already exist:
--   SELECT id FROM indicators WHERE id IN
--     ('budgetoffice_revenue_actual', 'budgetoffice_fiscal_deficit_actual');
--   -- expect 0 rows

BEGIN;

INSERT INTO indicators (id, name, unit, description, source) VALUES
  ('budgetoffice_revenue_actual', 'FGN Revenue (Actual, Quarterly)', 'Naira Billions',
   'Aggregate Federal Government of Nigeria revenue, current-quarter actual, from the Budget Office''s Quarterly Budget Implementation Report (Table 3.9, row "A").',
   'Budget Office'),
  ('budgetoffice_fiscal_deficit_actual', 'FGN Fiscal Deficit (Actual, Quarterly)', 'Naira Billions',
   'Federal Government of Nigeria aggregate fiscal deficit, current-quarter actual, from the Budget Office''s Quarterly Budget Implementation Report (Table 3.9, the row whose label contains "deficit").',
   'Budget Office');

-- Review the row count before COMMIT: INSERT 0 2.
-- If it errors on a duplicate key, STOP -- these ids already exist; do not
-- force it, re-check what's live first.
COMMIT;

-- Post-apply verification:
--   SELECT * FROM indicators WHERE id IN
--     ('budgetoffice_revenue_actual', 'budgetoffice_fiscal_deficit_actual');
--
-- After this is applied, the actual observation data is written by running
-- the connector itself (never by raw SQL -- values must come from the
-- connector's own PDF parsing, not be typed in by hand):
--   NPE_COLLECT_WRITE=true python -m collectors.runner --write
-- (needs SUPABASE_URL + SUPABASE_SERVICE_KEY in the environment; demo-safe
-- no-op otherwise.) That runs every connector in DEFAULT_CONNECTORS, so to
-- write only Budget Office's rows in isolation, run it with a Python one-
-- liner that passes connectors=[BudgetOfficeConnector()] instead.
