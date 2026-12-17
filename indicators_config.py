# NPEDATA - indicator metadata registry.
#
# Audit #78: main.py was a single 126KB/2100-line file; this dict alone was
# ~520 lines (a quarter of the file) of pure, static metadata with zero
# behavioral coupling to anything else in main.py -- no function reads or
# writes it except by lookup. Split out as the first, safest step: nothing
# here is ever monkeypatched in tests/test_main.py (only read), so this
# move changes zero test behavior. main.py imports it back with
# `from indicators_config import INDICATORS` so every existing
# `main.INDICATORS` reference (in main.py itself, in tests, in ai_assistant.py)
# keeps working unchanged -- same dict object, just defined here.
#
# Metadata for the indicators exposed as single time series through the
# analytics/export/ingestion endpoints in main.py.
INDICATORS = {
    "gdp_growth": {"name": "GDP Growth Rate", "unit": "Percent (%)", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_usd": {"name": "Nominal GDP", "unit": "USD Billions", "source": "World Bank", "frequency": "annual", "period_months": 12},
    "inflation": {"name": "Headline Inflation Rate", "unit": "Percent (%)", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "exchange_rate": {"name": "Exchange Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "mpr": {"name": "Monetary Policy Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "fx_reserves": {"name": "FX Reserves (Gross)", "unit": "USD Billions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "reserves_liquid": {"name": "FX Reserves (Liquid)", "unit": "USD Billions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "reserves_blocked": {"name": "FX Reserves (Blocked)", "unit": "USD Billions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "reserves_block_pct": {"name": "FX Reserves Blocked (%)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_closing": {"name": "NFEM Closing Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_highest": {"name": "NFEM Highest Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_lowest": {"name": "NFEM Lowest Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_weighted_avg": {"name": "NFEM Weighted Average Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_simple_avg": {"name": "NFEM Simple Average Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_deals_count": {"name": "NFEM Number of Deals", "unit": "Count", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_deals_count_interbank": {"name": "NFEM Number of Interbank Deals", "unit": "Count", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_total_turnover": {"name": "NFEM Total Turnover", "unit": "USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "nfem_interbank_turnover": {"name": "NFEM Interbank Turnover", "unit": "USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "currency_circulation_full": {"name": "Currency in Circulation", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_total_assets": {"name": "CBN Total Assets", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_total_liabilities": {"name": "CBN Total Liabilities", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_annual_total_assets": {"name": "CBN Total Assets (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    # CBN Five Year Financial Statements (frozen source, 1960-2012).
    # cbn_annual_ext_reserve/cbn_annual_cin_c/cbn_annual_surplus/
    # cbn_annual_total_income had live data from the original ETL but
    # no INDICATORS entry at all (same gap pattern found repeatedly
    # this session). The other 29 are genuinely new.
    "cbn_annual_ext_reserve": {"name": "CBN External Reserves (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_sdr_holdings": {"name": "Holdings of Special Drawing Rights (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_fed_govt_securities": {"name": "Fed Govt. Securities (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_rediscount_advances": {"name": "Rediscount & Loans/Advances (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_other_assets": {"name": "Other Assets (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_other_securities": {"name": "Other Securities / Investments (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_exchange_diff_promissory_notes": {"name": "Exchange Difference on Promissory Notes (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_fixed_assets": {"name": "Fixed Assets (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_deposits": {"name": "Deposits (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_instruments_issued": {"name": "CBN Instruments Issued (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_cin_c": {"name": "CBN Currency in Circulation (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_imf_sdr_allocation": {"name": "IMF Allocation for SDR (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_trade_debt_promissory_notes": {"name": "Trade Debt Promissory Notes (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_other_foreign_currency_liabilities": {"name": "Other Foreign Currency Liabilities (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_other_financial_liabilities": {"name": "Other Financial Liabilities (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_liabilities_subtotal": {"name": "Total Liabilities (Annual, Subtotal)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_share_capital": {"name": "Share Capital (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_general_reserve_fund": {"name": "General Reserve Fund (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_assets_revaluation_reserve": {"name": "Assets Revaluation Reserve (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_currency_revaluation_reserve": {"name": "Currency Revaluation Reserve (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_reserve_fund_inv_manager": {"name": "Reserve Fund Inv. Manager (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_total_capital_reserves": {"name": "Total Capital & Reserves (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_total_liabilities_equity": {"name": "Total Liabilities & Equity (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_contingent_liabilities": {"name": "Contingent Liabilities (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_total_income": {"name": "CBN Annual Total Income", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_provision_bad_debt": {"name": "Provision for Bad Debt (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_operating_expenses": {"name": "Operating Expenses (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_provisions_net": {"name": "Provisions, Net (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_exceptional_items": {"name": "Exceptional Items (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_surplus": {"name": "CBN Annual Surplus", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_transfer_general_reserve": {"name": "Transfer to General Reserve (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_surplus_to_fgn": {"name": "Surplus Available to F.G.N. (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    "cbn_annual_total_appropriation": {"name": "Total Appropriation (Annual)", "unit": "Naira Millions", "source": "CBN", "frequency": "annual", "period_months": 12},
    # CBN Statement of Assets & Liabilities (frozen source, Jan 2005 -
    # Nov 2023). cbn_gold/cbn_currency_issued had live data from the
    # original ETL but no INDICATORS entry at all (same gap pattern
    # found repeatedly this session).
    #
    # Unit for this whole block (and cbn_total_assets/cbn_total_liabilities
    # above) was "Naira" -- wrong by a factor of 1000, cross-validated 3
    # ways against the live data: cbn_total_assets ~N81tn (matches CBN's
    # real ~N87tn total assets); cbn_currency_issued ~N3.348tn in Nov 2023
    # matches currency_circulation_full's independently-sourced N3,347,716
    # million for the same month to within 0.01%; cbn_capital_subscribed is
    # a constant 5,000,000 which is exactly CBN's statutory N5,000,000,000
    # authorised capital (CBN Act 2007 s.9) read as thousands. The
    # /api/v1/cbn-balance-sheet endpoint already said "Naira Thousands" for
    # the same 4 series -- this INDICATORS block disagreed with its own
    # endpoint (#5/#40/#79/#111/#135).
    "cbn_gold": {"name": "Gold", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_convertible_currencies": {"name": "Convertible Currencies", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_imf_gold_tranche": {"name": "IMF Gold Tranche", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_sdr_holdings": {"name": "Special Drawing Rights (Holdings)", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_total_external_reserve": {"name": "Total External Reserve", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_fed_govt_securities": {"name": "Federal Government Securities (Holdings)", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_other_securities": {"name": "Other Securities", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_rediscount_advances": {"name": "Rediscount & Advances", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_other_assets": {"name": "Other Assets", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_fixed_assets": {"name": "Fixed Assets", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_capital_subscribed": {"name": "Capital Subscribed", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_general_reserves": {"name": "General Reserves", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_other_reserves": {"name": "Other Reserves", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_total_capitalization": {"name": "Total Capitalization", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_instruments_outstanding": {"name": "CBN Instruments (Outstanding)", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_currency_issued": {"name": "Currency In Circulation", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_govt_deposits": {"name": "Federal & State Govts. Deposits", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_bankers_deposits": {"name": "Bankers Deposits", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_other_deposits": {"name": "Other Deposits", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_total_deposits": {"name": "Total Deposits", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_other_liabilities": {"name": "Other Liabilities", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "wb_inflation": {"name": "Inflation, Consumer Prices (World Bank)", "unit": "Percent (%)", "source": "World Bank", "frequency": "annual", "period_months": 12},
    "wb_gdp_growth": {"name": "GDP Growth, Annual (World Bank)", "unit": "Percent (%)", "source": "World Bank", "frequency": "annual", "period_months": 12},
    "wb_gdp_usd": {"name": "GDP (current US$), World Bank", "unit": "USD", "source": "World Bank", "frequency": "annual", "period_months": 12},
    "wb_unemployment": {"name": "Unemployment, World Bank", "unit": "Percent (%) of labour force", "source": "World Bank", "frequency": "annual", "period_months": 12},
    "wb_exports_gdp": {"name": "Exports of Goods and Services (% of GDP)", "unit": "Percent (%) of GDP", "source": "World Bank", "frequency": "annual", "period_months": 12},
    "wb_fdi_usd": {"name": "Foreign Direct Investment, Net Inflows", "unit": "USD", "source": "World Bank", "frequency": "annual", "period_months": 12},
    "wb_population": {"name": "Population, Total (World Bank)", "unit": "Count", "source": "World Bank", "frequency": "annual", "period_months": 12},
    "imf_inflation": {"name": "Inflation, Average Consumer Prices (IMF)", "unit": "Percent (%)", "source": "IMF", "frequency": "annual", "period_months": 12},
    "imf_gdp_growth": {"name": "GDP Growth, Annual (IMF)", "unit": "Percent (%)", "source": "IMF", "frequency": "annual", "period_months": 12},
    "cbn_crude_oil_price": {"name": "Crude Oil Price (Bonny Light)", "unit": "USD per Barrel", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_oil_domestic_production": {"name": "Crude Oil Domestic Production", "unit": "Million Barrels Per Day", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_oil_export_volume": {"name": "Crude Oil Export Volume", "unit": "Million Barrels Per Day", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_crude_oil_price_daily": {"name": "Crude Oil Price (Daily)", "unit": "USD per Barrel", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_min_rediscount_rate": {"name": "Minimum Rediscount Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_121_150d": {"name": "Repo Rate (121-150 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_123_152d": {"name": "Repo Rate (123-152 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_151_181d": {"name": "Repo Rate (151-181 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_153_182d": {"name": "Repo Rate (153-182 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_183_212d": {"name": "Repo Rate (183-212 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_1_7d": {"name": "Repo Rate (1-7 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_213_242d": {"name": "Repo Rate (213-242 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_243_272d": {"name": "Repo Rate (243-272 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_273_302d": {"name": "Repo Rate (273-302 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_303_332d": {"name": "Repo Rate (303-332 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_31_60d": {"name": "Repo Rate (31-60 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_333_363d": {"name": "Repo Rate (333-363 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_33_62d": {"name": "Repo Rate (33-62 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_61_90d": {"name": "Repo Rate (61-90 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_63_92d": {"name": "Repo Rate (63-92 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_8_30d": {"name": "Repo Rate (8-30 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_8_32d": {"name": "Repo Rate (8-32 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_91_120d": {"name": "Repo Rate (91-120 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_91_180d": {"name": "Repo Rate (91-180 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repo_rate_93_122d": {"name": "Repo Rate (93-122 Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_repurchase_rate": {"name": "Repurchase (Repo) Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_reverse_repo_rate": {"name": "Reverse Repo Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_standing_deposit_rate": {"name": "Standing Deposit Facility Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_standing_lending_rate": {"name": "Standing Lending Facility Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_money_supply_m3": {"name": "Money Supply (M3)", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_bills_outstanding": {"name": "CBN Bills Outstanding", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_money_supply_m2": {"name": "Money Supply (M2)", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_quasi_money": {"name": "Quasi Money", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_narrow_money": {"name": "Narrow Money (M1)", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_currency_outside_banks": {"name": "Currency Outside Banks", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_demand_deposits": {"name": "Demand Deposits", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_net_foreign_assets": {"name": "Net Foreign Assets", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_net_domestic_assets": {"name": "Net Domestic Assets", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_net_domestic_credit": {"name": "Net Domestic Credit", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_credit_to_government": {"name": "Credit to Government", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_credit_to_government_federal": {"name": "Credit to Federal Government", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_mirror_accounts": {"name": "Mirror Accounts", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_credit_to_private_sector": {"name": "Credit to Private Sector", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_other_assets_net": {"name": "Other Assets (Net)", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_base_money": {"name": "Base Money", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_bank_reserves": {"name": "Bank Reserves", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_special_intervention_reserves": {"name": "Special Intervention Reserves", "unit": "Naira Millions", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_interbank_call_rate": {"name": "Interbank Call Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_treasury_bill_rate": {"name": "Treasury Bill Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_savings_deposit_rate": {"name": "Savings Deposit Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_deposit_rate_1m": {"name": "Deposit Rate (1-Month)", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_deposit_rate_3m": {"name": "Deposit Rate (3-Month)", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_deposit_rate_6m": {"name": "Deposit Rate (6-Month)", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_deposit_rate_12m": {"name": "Deposit Rate (12-Month)", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_prime_lending_rate": {"name": "Prime Lending Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_max_lending_rate": {"name": "Maximum Lending Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_ntb_91d": {"name": "Treasury Bill Rate (91-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_ntb_182d": {"name": "Treasury Bill Rate (182-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_ntb_364d": {"name": "Treasury Bill Rate (364-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_fgn_bond_5y": {"name": "FGN Bond Rate (5-Year)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_fgn_bond_7y": {"name": "FGN Bond Rate (7-Year)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_fgn_bond_10y": {"name": "FGN Bond Rate (10-Year)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_fgn_bond_15y": {"name": "FGN Bond Rate (15-Year)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_fgn_bond_20y": {"name": "FGN Bond Rate (20-Year)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_fgn_bond_25y": {"name": "FGN Bond Rate (25-Year)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_fgn_bond_30y": {"name": "FGN Bond Rate (30-Year)", "unit": "Percent (%)", "source": "CBN", "frequency": "policy decision", "period_months": 2},
    "cbn_nofr": {"name": "Nigerian Overnight Financing Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_nofr_volume": {"name": "NOFR Daily Volume", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_nofr_min_rate": {"name": "NOFR Minimum Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_nofr_max_rate": {"name": "NOFR Maximum Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_nofr_variation_range": {"name": "NOFR Daily Variation Range", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_nofri": {"name": "Nigerian Overnight Financing Rate Index (NOFRI)", "unit": "Index (base 1.0)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_nofr_30d_term": {"name": "NOFR 30-Day Compounded Term Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_nofr_90d_term": {"name": "NOFR 90-Day Compounded Term Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_nofr_180d_term": {"name": "NOFR 180-Day Compounded Term Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_obb_rate": {"name": "Open Buy Back (OBB) Rate", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_interbank_call_rate_daily": {"name": "Interbank Call Rate (Daily)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_interbank_rate_7d": {"name": "Interbank Rate (7-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_interbank_rate_30d": {"name": "Interbank Rate (30-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_interbank_rate_60d": {"name": "Interbank Rate (60-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_interbank_rate_90d": {"name": "Interbank Rate (90-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_interbank_rate_180d": {"name": "Interbank Rate (180-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_interbank_rate_360d": {"name": "Interbank Rate (360-Day)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    # CBN Financial Data (daily banking-system liquidity flows). Net Naira
    # flow amounts, distinct from the policy rates above (cbn_standing_
    # lending_rate, cbn_repurchase_rate, cbn_reverse_repo_rate etc.).
    "cbn_banks_opening_balance": {"name": "Opening Balances of Banks/Discount Houses", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_rediscounted_bills": {"name": "Rediscounted Bills", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_standing_lending_facility_flow": {"name": "Standing Lending Facility (Net Flow)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_standing_deposit_facility_flow": {"name": "Standing Deposit Facility (Net Flow)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_repo_flow": {"name": "Repo (Net Flow)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_reverse_repo_flow": {"name": "Reverse Repo (Net Flow)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_omo_sales": {"name": "OMO Sales/Under-Writing by MMDs", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_omo_repayment": {"name": "OMO Repayment", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_primary_market_sales": {"name": "Primary Market Sales (NTBs, FGN Bonds)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_primary_market_repayment": {"name": "Primary Market Repayment", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_crr_flow": {"name": "CRR (Debit/Credit)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_net_wdas": {"name": "Net Foreign Exchange Auction (WDAS)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_statutory_allocations": {"name": "Statutory Allocations (FAAC, VAT, etc.)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_jv_cash_call": {"name": "Joint Venture Cash Call Payment", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_net_clearing": {"name": "Net Clearing (Lagos/Abuja)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_ndic_premium": {"name": "NDIC Premium (Debit/Credit)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_other_major_flow": {"name": "Other Major (Debit/Credit)", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    # CBN OMO auctions, aggregated per auction date (tenor field is too
    # continuous/messy for a fixed-bucket scheme like NTB's 91/182/364).
    "cbn_omo_rate_avg": {"name": "OMO Weighted Average Rate (by amount sold)", "unit": "Percent (%)", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_omo_total_subscription": {"name": "OMO Total Subscription", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_omo_total_successful": {"name": "OMO Total Successful Bids", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_omo_amt_offered": {"name": "OMO Amount Offered", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_omo_total_repaid": {"name": "OMO Total Repaid", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cbn_omo_net_value": {"name": "OMO Net Value", "unit": "Naira Millions", "source": "CBN", "frequency": "daily", "period_months": 1},
    # Nominal GDP at current basic prices (full sector/sub-sector detail,
    # CBN GetAllNominalGDP). gdp_cp_* avoids collision with the existing
    # gdp_agriculture/etc ids, which are at constant prices -- a different
    # basis, and themselves a stale ETL leftover with no active connector.
    "gdp_cp_agriculture": {"name": "Agriculture (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_crop_production": {"name": "Crop Production (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_livestock": {"name": "Livestock (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_forestry": {"name": "Forestry (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_fishing": {"name": "Fishing (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_industry": {"name": "Industry (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_mining_and_quarrying": {"name": "Mining and Quarrying (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_crude_petroleum_and_natural_gas": {"name": "Crude Petroleum and Natural Gas (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_coal_mining": {"name": "Coal Mining (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_metal_ores": {"name": "Metal Ores (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_quarrying_and_other_minerals": {"name": "Quarrying and Other Minerals (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_manufacturing": {"name": "Manufacturing (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_oil_refining": {"name": "Oil Refining (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_cement": {"name": "Cement (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_food_beverage_and_tobacco": {"name": "Food, Beverage and Tobacco (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_textile_apparel_and_footwear": {"name": "Textile, Apparel and Footwear (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_wood_and_wood_products": {"name": "Wood and Wood Products (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_pulp_paper_and_paper_products": {"name": "Pulp, Paper and Paper Products (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_chemical_and_pharmaceutical_products": {"name": "Chemical and Pharmaceutical Products (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_non_metallic_products": {"name": "Non-Metallic Products (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_plastic_and_rubber_products": {"name": "Plastic and Rubber Products (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_electrical_and_electronics": {"name": "Electrical and Electronics (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_basic_metal_iron_and_steel": {"name": "Basic Metal, Iron and Steel (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_motor_vehicles_and_assembly": {"name": "Motor Vehicles and Assembly (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_other_manufacturing": {"name": "Other Manufacturing (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_electricity_gas_steam_and_air_con": {"name": "Electricity, Gas, Steam and Air Conditioning (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_water_supply_sewage_waste": {"name": "Water Supply, Sewage and Waste (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_construction": {"name": "Construction (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_services": {"name": "Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_trade": {"name": "Trade (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_accommodation_and_food_services": {"name": "Accommodation and Food Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_transportation_and_storage": {"name": "Transportation and Storage (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_road_transport": {"name": "Road Transport (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_rail_transport_and_pipelines": {"name": "Rail Transport and Pipelines (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_water_transport": {"name": "Water Transport (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_air_transport": {"name": "Air Transport (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_transport_services": {"name": "Transport Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_post_and_courier_services": {"name": "Post and Courier Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_information_and_communication": {"name": "Information and Communication (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_telecommunications_and_information_services": {"name": "Telecommunications and Information Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_publishing": {"name": "Publishing (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_motion_pictures_recording_music": {"name": "Motion Pictures, Sound Recording and Music Production (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_broadcasting": {"name": "Broadcasting (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_arts_entertainment_and_recreation": {"name": "Arts, Entertainment and Recreation (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_finance_and_insurance": {"name": "Finance and Insurance (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_financial_institutions": {"name": "Financial Institutions (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_insurance": {"name": "Insurance (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_real_estate": {"name": "Real Estate (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_professional_sci_and_tech_services": {"name": "Professional, Scientific and Technical Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_admin_and_support_services": {"name": "Administrative and Support Services; Business Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_public_administration": {"name": "Public Administration (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_education": {"name": "Education (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_human_health_and_social_services": {"name": "Human Health and Social Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_other_services": {"name": "Other Services (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_basic_prices": {"name": "GDP at Current Basic Prices", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_net_taxes_on_products": {"name": "Net Taxes on Products (Current Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cp_market_prices": {"name": "GDP at Current Market Prices", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    # Real GDP at constant basic prices (full sector/sub-sector detail,
    # CBN GetAllRealGDP). 7 of these ids (gdp_agriculture, gdp_industry,
    # gdp_manufacturing, gdp_construction, gdp_trade, gdp_services,
    # gdp_telecommunicationsAndInformationServices) are pre-existing --
    # they had live observation data but no INDICATORS entry at all (same
    # gap pattern as the multicurrency/wb_* ids found earlier this
    # session). The other 50 use gdp_real_* (parallel to gdp_cp_*).
    "gdp_agriculture": {"name": "Agriculture (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_crop_production": {"name": "Crop Production (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_livestock": {"name": "Livestock (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_forestry": {"name": "Forestry (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_fishing": {"name": "Fishing (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_industry": {"name": "Industry (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_mining_and_quarrying": {"name": "Mining and Quarrying (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_crude_petroleum_and_natural_gas": {"name": "Crude Petroleum and Natural Gas (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_coal_mining": {"name": "Coal Mining (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_metal_ores": {"name": "Metal Ores (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_quarrying_and_other_minerals": {"name": "Quarrying and Other Minerals (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_manufacturing": {"name": "Manufacturing (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_oil_refining": {"name": "Oil Refining (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_cement": {"name": "Cement (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_food_beverage_and_tobacco": {"name": "Food, Beverage and Tobacco (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_textile_apparel_and_footwear": {"name": "Textile, Apparel and Footwear (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_wood_and_wood_products": {"name": "Wood and Wood Products (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_pulp_paper_and_paper_products": {"name": "Pulp, Paper and Paper Products (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_chemical_and_pharmaceutical_products": {"name": "Chemical and Pharmaceutical Products (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_non_metallic_products": {"name": "Non-Metallic Products (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_plastic_and_rubber_products": {"name": "Plastic and Rubber Products (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_electrical_and_electronics": {"name": "Electrical and Electronics (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_basic_metal_iron_and_steel": {"name": "Basic Metal, Iron and Steel (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_motor_vehicles_and_assembly": {"name": "Motor Vehicles and Assembly (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_other_manufacturing": {"name": "Other Manufacturing (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_electricity_gas_steam_and_air_con": {"name": "Electricity, Gas, Steam and Air Conditioning (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_water_supply_sewage_waste": {"name": "Water Supply, Sewage and Waste (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_construction": {"name": "Construction (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_services": {"name": "Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_trade": {"name": "Trade (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_accommodation_and_food_services": {"name": "Accommodation and Food Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_transportation_and_storage": {"name": "Transportation and Storage (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_road_transport": {"name": "Road Transport (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_rail_transport_and_pipelines": {"name": "Rail Transport and Pipelines (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_water_transport": {"name": "Water Transport (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_air_transport": {"name": "Air Transport (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_transport_services": {"name": "Transport Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_post_and_courier_services": {"name": "Post and Courier Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_information_and_communication": {"name": "Information and Communication (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_telecommunicationsAndInformationServices": {"name": "Telecommunications and Information Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_publishing": {"name": "Publishing (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_motion_pictures_recording_music": {"name": "Motion Pictures, Sound Recording and Music Production (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_broadcasting": {"name": "Broadcasting (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_arts_entertainment_and_recreation": {"name": "Arts, Entertainment and Recreation (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_finance_and_insurance": {"name": "Finance and Insurance (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_financial_institutions": {"name": "Financial Institutions (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_insurance": {"name": "Insurance (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_real_estate": {"name": "Real Estate (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_professional_sci_and_tech_services": {"name": "Professional, Scientific and Technical Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_admin_and_support_services": {"name": "Administrative and Support Services; Business Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_public_administration": {"name": "Public Administration (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_education": {"name": "Education (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_human_health_and_social_services": {"name": "Human Health and Social Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_other_services": {"name": "Other Services (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_basic_prices": {"name": "GDP at Constant Basic Prices", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_net_taxes_on_products": {"name": "Net Taxes on Products (Constant Prices)", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_real_market_prices": {"name": "GDP at Constant Market Prices", "unit": "Naira Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    # CBN International Payments (monthly). "total" meant something
    # broader pre-~2007 than loc+remit+debt; captured as-is, not corrected.
    "cbn_letters_of_credit": {"name": "Letters of Credit", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_total_direct_remittances": {"name": "Total Direct Remittances", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_debt_service_payments": {"name": "Debt Service/Payments", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_int_payments_total": {"name": "International Payments Total", "unit": "Naira Thousands", "source": "CBN", "frequency": "monthly", "period_months": 1},
    # CBN Monthly Average Exchange Rates of the Naira (frozen source,
    # Jan 2004 - Apr 2021). cbn_usd_bdc_rate is the parallel/black-market
    # rate, not captured anywhere else on the platform.
    #
    # Units for this group and the per-currency buying/central/selling
    # rates below were all plain "NGN" -- ambiguous (a raw amount, or a
    # rate?) and, concretely, not what shared.js's npeFormat() was
    # already written to expect: its unit regex specifically matches
    # "per <3-letter code>" / "naira per" (project/frontend/shared.js,
    # the exchange_rate/nfem_* indicators already used this), so these
    # were silently falling through to a generic fallback branch instead
    # of the one actually written for them. Fixed to "Naira per <CODE>"
    # to match that existing convention and that existing regex.
    "cbn_usd_wdas_rate": {"name": "USD Rate (Official/WDAS, Monthly Avg)", "unit": "Naira per USD", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_usd_ifem_rate": {"name": "USD Rate (Interbank/IFEM, Monthly Avg)", "unit": "Naira per USD", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_usd_bdc_rate": {"name": "USD Rate (Bureau-de-Change/Parallel Market, Monthly Avg)", "unit": "Naira per USD", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_gbp_monthly_avg": {"name": "GBP Rate (Monthly Avg)", "unit": "Naira per GBP", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_eur_monthly_avg": {"name": "EUR Rate (Monthly Avg)", "unit": "Naira per EUR", "source": "CBN", "frequency": "monthly", "period_months": 1},
    "cbn_cfa_monthly_avg": {"name": "CFA Rate (Monthly Avg)", "unit": "Naira per CFA", "source": "CBN", "frequency": "monthly", "period_months": 1},
    # Multicurrency cross rates (CBN GetAllExchangeRates). These 33 ids already
    # existed in the live `indicators` table and had observation data from the
    # original one-time ETL, but had no INDICATORS entry here -- meaning
    # /api/v1/analytics/usd_buying 404'd as "Unknown indicator" even though the
    # data existed. dkk_* and jpy_* (Danish Krone, Yen) are genuinely new.
    "aed_buying": {"name": "UAE DIRHAM Buying Rate", "unit": "Naira per AED", "source": "CBN", "frequency": "daily", "period_months": 1},
    "aed_central": {"name": "UAE DIRHAM Central Rate", "unit": "Naira per AED", "source": "CBN", "frequency": "daily", "period_months": 1},
    "aed_selling": {"name": "UAE DIRHAM Selling Rate", "unit": "Naira per AED", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cfa_buying": {"name": "CFA Buying Rate", "unit": "Naira per CFA", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cfa_central": {"name": "CFA Central Rate", "unit": "Naira per CFA", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cfa_selling": {"name": "CFA Selling Rate", "unit": "Naira per CFA", "source": "CBN", "frequency": "daily", "period_months": 1},
    "chf_buying": {"name": "SWISS FRANC Buying Rate", "unit": "Naira per CHF", "source": "CBN", "frequency": "daily", "period_months": 1},
    "chf_central": {"name": "SWISS FRANC Central Rate", "unit": "Naira per CHF", "source": "CBN", "frequency": "daily", "period_months": 1},
    "chf_selling": {"name": "SWISS FRANC Selling Rate", "unit": "Naira per CHF", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cny_buying": {"name": "YUAN/RENMINBI Buying Rate", "unit": "Naira per CNY", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cny_central": {"name": "YUAN/RENMINBI Central Rate", "unit": "Naira per CNY", "source": "CBN", "frequency": "daily", "period_months": 1},
    "cny_selling": {"name": "YUAN/RENMINBI Selling Rate", "unit": "Naira per CNY", "source": "CBN", "frequency": "daily", "period_months": 1},
    "dkk_buying": {"name": "DANISH KRONA Buying Rate", "unit": "Naira per DKK", "source": "CBN", "frequency": "daily", "period_months": 1},
    "dkk_central": {"name": "DANISH KRONA Central Rate", "unit": "Naira per DKK", "source": "CBN", "frequency": "daily", "period_months": 1},
    "dkk_selling": {"name": "DANISH KRONA Selling Rate", "unit": "Naira per DKK", "source": "CBN", "frequency": "daily", "period_months": 1},
    "eur_buying": {"name": "EURO Buying Rate", "unit": "Naira per EUR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "eur_central": {"name": "EURO Central Rate", "unit": "Naira per EUR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "eur_selling": {"name": "EURO Selling Rate", "unit": "Naira per EUR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "gbp_buying": {"name": "POUNDS STERLING Buying Rate", "unit": "Naira per GBP", "source": "CBN", "frequency": "daily", "period_months": 1},
    "gbp_central": {"name": "POUNDS STERLING Central Rate", "unit": "Naira per GBP", "source": "CBN", "frequency": "daily", "period_months": 1},
    "gbp_selling": {"name": "POUNDS STERLING Selling Rate", "unit": "Naira per GBP", "source": "CBN", "frequency": "daily", "period_months": 1},
    "jpy_buying": {"name": "YEN Buying Rate", "unit": "Naira per JPY", "source": "CBN", "frequency": "daily", "period_months": 1},
    "jpy_central": {"name": "YEN Central Rate", "unit": "Naira per JPY", "source": "CBN", "frequency": "daily", "period_months": 1},
    "jpy_selling": {"name": "YEN Selling Rate", "unit": "Naira per JPY", "source": "CBN", "frequency": "daily", "period_months": 1},
    "sar_buying": {"name": "RIYAL Buying Rate", "unit": "Naira per SAR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "sar_central": {"name": "RIYAL Central Rate", "unit": "Naira per SAR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "sar_selling": {"name": "RIYAL Selling Rate", "unit": "Naira per SAR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "sdr_buying": {"name": "SDR Buying Rate", "unit": "Naira per SDR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "sdr_central": {"name": "SDR Central Rate", "unit": "Naira per SDR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "sdr_selling": {"name": "SDR Selling Rate", "unit": "Naira per SDR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "usd_buying": {"name": "US DOLLAR Buying Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "usd_central": {"name": "US DOLLAR Central Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "usd_selling": {"name": "US DOLLAR Selling Rate", "unit": "Naira per USD", "source": "CBN", "frequency": "daily", "period_months": 1},
    "waua_buying": {"name": "WAUA Buying Rate", "unit": "Naira per WAUA", "source": "CBN", "frequency": "daily", "period_months": 1},
    "waua_central": {"name": "WAUA Central Rate", "unit": "Naira per WAUA", "source": "CBN", "frequency": "daily", "period_months": 1},
    "waua_selling": {"name": "WAUA Selling Rate", "unit": "Naira per WAUA", "source": "CBN", "frequency": "daily", "period_months": 1},
    "zar_buying": {"name": "SOUTH AFRICAN RAND Buying Rate", "unit": "Naira per ZAR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "zar_central": {"name": "SOUTH AFRICAN RAND Central Rate", "unit": "Naira per ZAR", "source": "CBN", "frequency": "daily", "period_months": 1},
    "zar_selling": {"name": "SOUTH AFRICAN RAND Selling Rate", "unit": "Naira per ZAR", "source": "CBN", "frequency": "daily", "period_months": 1},
    # NBS state-level CPI (pilot). Table-5 of NBS's monthly CPI Excel
    # reports -- 37 states (36 + FCT), Food and All-Items index each.
    # Not retroactively rebased: values jump discontinuously at NBS's
    # Nov 2024 CPI rebasing boundary, same as CBN's own inflation indices.
    "nbs_cpi_abia_food": {"name": "Abia CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_abia_all": {"name": "Abia CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_adamawa_food": {"name": "Adamawa CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_adamawa_all": {"name": "Adamawa CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_akwa_ibom_food": {"name": "Akwa Ibom CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_akwa_ibom_all": {"name": "Akwa Ibom CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_anambra_food": {"name": "Anambra CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_anambra_all": {"name": "Anambra CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_bauchi_food": {"name": "Bauchi CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_bauchi_all": {"name": "Bauchi CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_bayelsa_food": {"name": "Bayelsa CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_bayelsa_all": {"name": "Bayelsa CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_benue_food": {"name": "Benue CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_benue_all": {"name": "Benue CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_borno_food": {"name": "Borno CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_borno_all": {"name": "Borno CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_cross_river_food": {"name": "Cross River CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_cross_river_all": {"name": "Cross River CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_delta_food": {"name": "Delta CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_delta_all": {"name": "Delta CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_ebonyi_food": {"name": "Ebonyi CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_ebonyi_all": {"name": "Ebonyi CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_edo_food": {"name": "Edo CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_edo_all": {"name": "Edo CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_ekiti_food": {"name": "Ekiti CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_ekiti_all": {"name": "Ekiti CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_enugu_food": {"name": "Enugu CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_enugu_all": {"name": "Enugu CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_fct_abuja_food": {"name": "Abuja (FCT) CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_fct_abuja_all": {"name": "Abuja (FCT) CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_gombe_food": {"name": "Gombe CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_gombe_all": {"name": "Gombe CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_imo_food": {"name": "Imo CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_imo_all": {"name": "Imo CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_jigawa_food": {"name": "Jigawa CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_jigawa_all": {"name": "Jigawa CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kaduna_food": {"name": "Kaduna CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kaduna_all": {"name": "Kaduna CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kano_food": {"name": "Kano CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kano_all": {"name": "Kano CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_katsina_food": {"name": "Katsina CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_katsina_all": {"name": "Katsina CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kebbi_food": {"name": "Kebbi CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kebbi_all": {"name": "Kebbi CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kogi_food": {"name": "Kogi CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kogi_all": {"name": "Kogi CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kwara_food": {"name": "Kwara CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_kwara_all": {"name": "Kwara CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_lagos_food": {"name": "Lagos CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_lagos_all": {"name": "Lagos CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_nasarawa_food": {"name": "Nasarawa CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_nasarawa_all": {"name": "Nasarawa CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_niger_food": {"name": "Niger CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_niger_all": {"name": "Niger CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_ogun_food": {"name": "Ogun CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_ogun_all": {"name": "Ogun CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_ondo_food": {"name": "Ondo CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_ondo_all": {"name": "Ondo CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_osun_food": {"name": "Osun CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_osun_all": {"name": "Osun CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_oyo_food": {"name": "Oyo CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_oyo_all": {"name": "Oyo CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_plateau_food": {"name": "Plateau CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_plateau_all": {"name": "Plateau CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_rivers_food": {"name": "Rivers CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_rivers_all": {"name": "Rivers CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_sokoto_food": {"name": "Sokoto CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_sokoto_all": {"name": "Sokoto CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_taraba_food": {"name": "Taraba CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_taraba_all": {"name": "Taraba CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_yobe_food": {"name": "Yobe CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_yobe_all": {"name": "Yobe CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_zamfara_food": {"name": "Zamfara CPI (Food)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "nbs_cpi_zamfara_all": {"name": "Zamfara CPI (All Items)", "unit": "Index", "source": "NBS", "frequency": "monthly", "period_months": 1},
    # DMO Total Public Debt (quarterly, back to 2012). External+Domestic
    # should sum to the Total; a document that doesn't reconcile is
    # dropped entirely by the connector rather than guessed.
    "dmo_total_external_debt_usd": {"name": "Total External Debt (USD)", "unit": "USD Millions", "source": "DMO", "frequency": "quarterly", "period_months": 3},
    "dmo_total_external_debt_ngn": {"name": "Total External Debt (NGN)", "unit": "Naira Millions", "source": "DMO", "frequency": "quarterly", "period_months": 3},
    "dmo_total_domestic_debt_usd": {"name": "Total Domestic Debt (USD)", "unit": "USD Millions", "source": "DMO", "frequency": "quarterly", "period_months": 3},
    "dmo_total_domestic_debt_ngn": {"name": "Total Domestic Debt (NGN)", "unit": "Naira Millions", "source": "DMO", "frequency": "quarterly", "period_months": 3},
    "dmo_total_public_debt_usd": {"name": "Total Public Debt (USD)", "unit": "USD Millions", "source": "DMO", "frequency": "quarterly", "period_months": 3},
    "dmo_total_public_debt_ngn": {"name": "Total Public Debt (NGN)", "unit": "Naira Millions", "source": "DMO", "frequency": "quarterly", "period_months": 3},
    # Audit #92: FMDQ's own market-data page lists NIBOR under "Data
    # Redistribution" as available only "upon obtaining a licence from
    # FMDQ Exchange" -- confirmed live at fmdqgroup.com/exchange/market-data/
    # on 2026-12-07. This project has no such licence, so the 4
    # fmdq_nibor_* indicators are intentionally NOT registered here and
    # not served by the API. collectors/fmdq_nibor.py is kept (parsing
    # logic + its own tests still run) but is no longer in
    # DEFAULT_CONNECTORS, so no new rows are collected. The already-
    # collected rows in the live DB are a separate, reviewable removal:
    # see project/database/corrections/2026-12-07_fmdq_nibor_licence_removal.sql.
    # Budget Office of the Federation, quarterly, back to 2009. Only
    # Revenue and Fiscal Deficit -- the two headline figures robust
    # against this report's row-label drift across years (confirmed by
    # direct inspection of 2018/2021/2026 samples before scoping down
    # from a 5-metric pilot to these 2).
    "budgetoffice_revenue_actual": {"name": "FGN Revenue (Actual, Quarterly)", "unit": "Naira Billions", "source": "Budget Office", "frequency": "quarterly", "period_months": 3},
    "budgetoffice_fiscal_deficit_actual": {"name": "FGN Fiscal Deficit (Actual, Quarterly)", "unit": "Naira Billions", "source": "Budget Office", "frequency": "quarterly", "period_months": 3},

    # Audit #111: these 50 ids are live in the DB (correct data, already
    # reachable via raw Supabase queries and the dashboard) but were absent
    # from this dict -- and main.py's analytics/export endpoints use
    # `indicator_id not in INDICATORS` as a hard allowlist, so they were
    # unreachable through those endpoints specifically. name/unit/source
    # below are copied verbatim from the live `indicators` table (ground
    # truth); frequency/period_months are derived empirically from each
    # id's own `observations` date spacing (the live DB has no frequency
    # column of its own -- a migration to add one is still pending).
    #
    # NOT included here, on purpose, after checking each one individually:
    #   - fmdq_nibor_1m/3m/6m/on: audit #92 licensing exclusion (FMDQ
    #     requires a redistribution licence this project doesn't have;
    #     main.py and runner.py already deliberately omit these).
    #   - currency_circulation: cbn_macro_indicators.py's own comment
    #     already documents this as an exact duplicate of the active
    #     "currency_circulation_full" indicator.
    #   - nfem_rate, nfem_no_deals, nfem_turnover, nfem_interbank_deals:
    #     cbn_nfem.py's FIELD_MAP shows the live connector no longer writes
    #     to these ids -- all 4 are frozen legacy duplicates of indicators
    #     already registered (nfem_closing/simple_avg/weighted_avg,
    #     nfem_deals_count, nfem_total_turnover respectively). Registering
    #     stale duplicates alongside their active replacements would
    #     reintroduce the #113-style dual-scheme confusion this dict
    #     otherwise avoids.
    #
    # Flagged, not guessed:
    #   - eur_rate/gbp_rate have no active collector (grepped) and only a
    #     handful of irregularly-spaced historical points -- "irregular",
    #     not a real cadence claim.
    #   - fx_reserves_gross has zero rows in `observations` today -- gets
    #     "unknown" rather than an invented frequency.
    #   - gdp_chemicalAndPharmaceuticalProducts/financeAndInsurance/
    #     netTaxesOnProducts/postAndCourierServices/pulpPaperAndPaperProducts/
    #     transportServices also have zero rows; "quarterly"/3 here is
    #     inferred from every other gdp_* sibling id's own established
    #     convention in this file, not from these ids' own (nonexistent)
    #     data.
    "eur_rate": {"name": "EUR/NGN Exchange Rate", "unit": "NGN per EUR", "source": "CBN", "frequency": "irregular", "period_months": 1},
    "fx_reserves_gross": {"name": "FX Reserves - Gross Daily", "unit": "USD", "source": "CBN", "frequency": "unknown", "period_months": 1},
    "gbp_rate": {"name": "GBP/NGN Exchange Rate", "unit": "NGN per GBP", "source": "CBN", "frequency": "irregular", "period_months": 1},
    "gdp_accommodationAndFoodServices": {"name": "Real GDP - accommodation And Food Services", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_airTransport": {"name": "Real GDP - air Transport", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_artsEntertainmentAndRecreation": {"name": "Real GDP - arts Entertainment And Recreation", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_basicMetalIronAndSteel": {"name": "Real GDP - basic Metal Iron And Steel", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_broadcasting": {"name": "Real GDP - broadcasting", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cement": {"name": "Real GDP - cement", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_chemicalAndPharmaceuticalProducts": {"name": "Real GDP - chemical And Pharmaceutical Products", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_coalMining": {"name": "Real GDP - coal Mining", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_cropProduction": {"name": "Real GDP - crop Production", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_crudePetroleumAndNaturalGas": {"name": "Real GDP - crude Petroleum And Natural Gas", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_electricalAndElectronics": {"name": "Real GDP - electrical And Electronics", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_electricityGasSteamAndAirCon": {"name": "Real GDP - electricity Gas Steam And Air Con", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_financeAndInsurance": {"name": "Real GDP - finance And Insurance", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_fishing": {"name": "Real GDP - fishing", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_foodBeverageAndTobacco": {"name": "Real GDP - food Beverage And Tobacco", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_forestry": {"name": "Real GDP - forestry", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_gdPatCurrentMarketPrices": {"name": "Real GDP - gd Pat Current Market Prices", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_informationAndCommunication": {"name": "Real GDP - information And Communication", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_livestock": {"name": "Real GDP - livestock", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_metalOres": {"name": "Real GDP - metal Ores", "unit": "NGN Billions", "source": "NBS", "frequency": "annual", "period_months": 12},
    "gdp_miningAndQuarrying": {"name": "Real GDP - mining And Quarrying", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_motionPicturesSoundRecordingAndMusicProduction": {"name": "Real GDP - motion Pictures Sound Recording And Music Production", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_motorVehiclesAndAssembly": {"name": "Real GDP - motor Vehicles And Assembly", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_netTaxesOnProducts": {"name": "Real GDP - net Taxes On Products", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_nonMetallicProducts": {"name": "Real GDP - non Metallic Products", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_oilRefining": {"name": "Real GDP - oil Refining", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_otherManufacturing": {"name": "Real GDP - other Manufacturing", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_plasticAndRubberProducts": {"name": "Real GDP - plastic And Rubber Products", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_postAndCourierServices": {"name": "Real GDP - post And Courier Services", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_publishing": {"name": "Real GDP - publishing", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_pulpPaperAndPaperProducts": {"name": "Real GDP - pulp Paper And Paper Products", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_quarryingAndOtherMinerals": {"name": "Real GDP - quarrying And Other Minerals", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_railTransportAndPipelines": {"name": "Real GDP - rail Transport And Pipelines", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_roadTransport": {"name": "Real GDP - road Transport", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_textileApparelAndFootwear": {"name": "Real GDP - textile Apparel And Footwear", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_transportServices": {"name": "Real GDP - transport Services", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_transportationAndStorage": {"name": "Real GDP - transportation And Storage", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_waterSupplySewageWaste": {"name": "Real GDP - water Supply Sewage Waste", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_waterTransport": {"name": "Real GDP - water Transport", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "gdp_woodAndWoodProducts": {"name": "Real GDP - wood And Wood Products", "unit": "NGN Billions", "source": "NBS", "frequency": "quarterly", "period_months": 3},
    "inflation_avg": {"name": "Headline Inflation 12-Month Average", "unit": "%", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "inflation_core": {"name": "Core Inflation Year-on-Year", "unit": "%", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "inflation_core_avg": {"name": "Core Inflation 12-Month Average", "unit": "%", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "inflation_core_energy": {"name": "Core Inflation Excl Energy Year-on-Year", "unit": "%", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "inflation_core_energy_avg": {"name": "Core Inflation Excl Energy 12-Month Average", "unit": "%", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "inflation_food": {"name": "Food Inflation Year-on-Year", "unit": "%", "source": "NBS", "frequency": "monthly", "period_months": 1},
    "inflation_food_avg": {"name": "Food Inflation 12-Month Average", "unit": "%", "source": "NBS", "frequency": "monthly", "period_months": 1},
}
