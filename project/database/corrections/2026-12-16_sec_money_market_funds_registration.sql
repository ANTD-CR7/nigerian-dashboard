-- Register 52 SEC money-market mutual fund indicators so the new
-- collectors/sec_money_market_funds.py connector can write observations for
-- them. observations.indicator_id has a FK to indicators(id) (setup.sql), so
-- these rows must exist before any observation row for them can be inserted
-- -- same prerequisite already satisfied for every dmo_*/fmdq_*/budgetoffice_*
-- id from earlier connector work this project has done.
--
-- NOT APPLIED by this script being present in the repo. Per CLAUDE.md Hard
-- Rule #1, no agent write ran against the live database. This is a
-- reviewable script for a human to run in the Supabase SQL Editor.
--
-- Source: Securities and Exchange Commission Nigeria (sec.gov.ng), "Monthly
-- Update on Registered Mutual Funds" (also titled "Monthly NAV for CIS" in
-- some years) -- one xlsx per month, linked from a per-year index page under
-- /for-operators/keep-track-of-capital-market-data/net-asset-value-data/
-- monthly-net-asset-value-for-collective-investment-schemes/. No WAF
-- encountered (plain unauthenticated GET), confirmed live 2026-12-16.
--
-- Value is each fund's own "RETURN ON EQUITY (ROE)" column for that month,
-- which the source stores as a fraction (e.g. 0.0153) -- scaled x100 by the
-- connector to match this project's Percent (%) convention (mpr/inflation
-- store e.g. 23.0000 for 23%, confirmed live). This is a MONTHLY return, not
-- an annualised yield -- named and labelled as such in both this file and
-- indicators_config.py, even though the "yields" wording in the source tweet
-- that prompted this work used that looser term. See [[project_data_scope_
-- north_star]] in memory for why this category was prioritized.
--
-- Fund list is whatever SEC itself reports as a "MONEY MARKET FUNDS" section
-- row across 2026's monthly files (52 distinct funds, confirmed live
-- 2026-12-16) -- not a hand-picked or guessed list. A fund's id is a slug of
-- its own name as SEC spells it, including any source typo (e.g.
-- "secmmf_mango_naira_money_maket_fund" -- SEC's own file spells it "Maket",
-- not "Market") -- kept faithful to the primary source rather than silently
-- corrected, same principle as collectors/budget_office.py's row-label
-- handling.
--
-- Pre-flight check (read-only) -- confirm none of these 52 ids already
-- exist:
--   SELECT id FROM indicators WHERE id LIKE 'secmmf_%';
--   -- expect 0 rows

BEGIN;

INSERT INTO indicators (id, name, unit, description, source) VALUES
  ('secmmf_afrinvest_plutus_fund', 'Afrinvest Plutus Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Afrinvest Plutus Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_aiico_money_market_fund', 'AIICO Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the AIICO Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_alpha10_money_market_fund', 'Alpha10 Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Alpha10 Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_anchoria_money_market_fund', 'Anchoria Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Anchoria Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_apel_wealth_money_market_fund', 'Apel Wealth Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Apel Wealth Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_arm_money_market_fund', 'ARM Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the ARM Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_ava_gam_money_market_fund', 'AVA GAM Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the AVA GAM Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_axa_mansard_money_market_fund', 'AXA Mansard Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the AXA Mansard Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_cardinalstone_money_market_fund', 'CardinalStone Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the CardinalStone Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_chapel_hill_denham_money_market_fund', 'Chapel Hill Denham Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Chapel Hill Denham Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_comercio_partners_money_market_fund', 'Comercio Partners Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Comercio Partners Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_coral_money_market_fund', 'Coral Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Coral Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_cordros_money_market_fund', 'Cordros Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Cordros Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_coronation_money_market_fund', 'Coronation Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Coronation Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_dlm_money_market_fund', 'DLM Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the DLM Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_edc_money_market_class_a', 'EDC Money Market Class A - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the EDC Money Market Class A, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_edc_money_market_class_b', 'EDC Money Market Class B - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the EDC Money Market Class B, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_emerging_africa_money_market_fund', 'Emerging Africa Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Emerging Africa Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_faam_money_market_fund', 'FAAM Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the FAAM Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_fbn_money_market_fund', 'FBN Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the FBN Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_fcmbam_money_market_fund', 'FCMBAM Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the FCMBAM Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_first_ally_money_market_fund', 'First Ally Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the First Ally Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_first_asset_money_market_fund', 'First Asset Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the First Asset Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_fsl_money_market_fund', 'FSL Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the FSL Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_fundvine_money_market_fund', 'Fundvine Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Fundvine Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_gdl_money_market_fund', 'GDL Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the GDL Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_greenwich_plus_money_market', 'Greenwich Plus Money Market - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Greenwich Plus Money Market, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_gti_money_market_fund', 'GTI  Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the GTI  Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_guaranty_trust_investment_fund_724', 'Guaranty Trust Investment Fund 724 - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Guaranty Trust Investment Fund 724, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_guaranty_trust_money_market_fund', 'Guaranty Trust Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Guaranty Trust Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_legacy_money_market_fund', 'Legacy Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Legacy Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_mango_naira_money_maket_fund', 'Mango Naira Money Maket Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Mango Naira Money Maket Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_meristem_money_market_fund', 'Meristem Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Meristem Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_myrtle_nest_mynest_money_market_fund', 'Myrtle Nest(MyNest Money Market Fund) - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Myrtle Nest(MyNest Money Market Fund), from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_norrenberger_money_market_fund', 'Norrenberger Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Norrenberger Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_nova_prime_money_market_fund', 'NOVA Prime Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the NOVA Prime Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_pacam_money_market_fund', 'PACAM Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the PACAM Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_page_money_market_fund', 'Page Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Page Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_parthian_money_market_fund', 'Parthian Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Parthian Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_radix_money_market_fund', 'Radix Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Radix Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_rmbn_money_market_fund', 'RMBN Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the RMBN Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_rt_briscoe_savings_investment_fund', 'RT Briscoe Savings & Investment Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the RT Briscoe Savings & Investment Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_samtl_money_market_income_fund', 'Samtl Money Market Income Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Samtl Money Market Income Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_scm_capital_money_market_fund', 'SCM Capital Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the SCM Capital Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_stanbic_ibtc_money_market_fund', 'Stanbic IBTC Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Stanbic IBTC Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_stl_money_market_fund', 'STL Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the STL Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_trustbanc_money_market_fund', 'Trustbanc Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Trustbanc Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_united_capital_money_market_fund', 'United Capital Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the United Capital Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_valualliance_money_market_fund', 'ValuAlliance Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the ValuAlliance Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_vetiva_money_market_fund', 'Vetiva Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Vetiva Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_zedcrest_money_market_fund', 'Zedcrest Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Zedcrest Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC'),
  ('secmmf_zenith_money_market_fund', 'Zenith Money Market Fund - Monthly Return (ROE, SEC Money Market Fund)', 'Percent (%)',
   'Monthly Return on Equity (ROE) for the Zenith Money Market Fund, from SEC Nigeria''s Monthly Update on Registered Mutual Funds (Collective Investment Schemes), Money Market Funds section.',
   'SEC');

-- Review the row count before COMMIT: INSERT 0 52.
-- If it errors on a duplicate key, STOP -- these ids already exist; do not
-- force it, re-check what's live first.
COMMIT;

-- Post-apply verification:
--   SELECT count(*) FROM indicators WHERE id LIKE 'secmmf_%';
--   -- expect 52
--
-- After this is applied, the actual observation data is written by running
-- the connector itself (never by raw SQL -- values must come from the
-- connector's own xlsx parsing, not be typed in by hand):
--   NPE_COLLECT_WRITE=true python -m collectors.runner --write
-- (needs SUPABASE_URL + SUPABASE_SERVICE_KEY in the environment; demo-safe
-- no-op otherwise.) That runs every connector in DEFAULT_CONNECTORS, so to
-- write only this connector's rows in isolation, run it with a Python
-- one-liner that passes connectors=[SECMoneyMarketFundConnector()] instead.
