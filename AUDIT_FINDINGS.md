# NPEDATA — Audit Findings & Remediation Plan

External red-team of `ANTD-CR7/nigerian-dashboard` (dashboard + Open API + collectors).
140 findings. This file is written for an AI coding agent (Claude Code) to work through.

---

## How to use this file

1. Read **Ground rules** below before changing anything.
2. Work in **priority order** (Phase 0 → 4). Do not jump to cosmetic items while critical ones are open.
3. For each item: the location, the problem, and the intended fix are given. Confirm the problem still exists before fixing (some live data may have moved since the audit on 2026-11-27).
4. Each finding has a stable ID (`#1`…`#140`) and a severity: **CRITICAL / HIGH / MEDIUM / LOW**.

## Ground rules (do not skip)

- **Never issue write/UPDATE/DELETE/INSERT calls against the live Supabase database** to "test" anything. The public anon key is in the repo; a test write to `observation_vintages` is **permanent and irreversible by design** (see #2). Verify RLS via the Supabase dashboard (Advisors → Security) or the non-destructive probe in Phase 0 only.
- **Deploy auto-publishes from `main`** (`.github/workflows/deploy.yml`). A bad merge goes live immediately. Work on a branch; open a PR; do not push straight to `main`.
- **Do not "correct" any economic figure from memory or from an LLM.** Every data fix must be verified against the official primary source (CBN communiqué, NBS CPI/GDP report, World Bank WDI). Cite the source in the commit.
- **The live database — not the repo seed — is the source of truth for current values.** The seed (`project/database/seed/`) is stale (126 indicators vs ~438 live; see #85). Don't assume seed == live.
- **Do not commit secrets.** Rotating the exposed anon key only helps *after* RLS is enabled (#1, #107).
- Keep the dashboard (`shared.js` + `*.html`) and the API (`main.py`) in sync — many bugs exist because a fix landed in only one (#39).

---

## Priority plan

### Phase 0 — Confirm the critical unknown (do first, ~5 min)
Finding **#1** (public key can write to the DB) was not confirmable externally. Confirm it before anything else:
- Supabase dashboard → **Advisors → Security**. If `observations`, `indicators`, or `data_sources` show "RLS disabled in public", #1 is confirmed.
- OR run this **non-destructive** external probe (matches zero rows / fails a NOT NULL check, so nothing is written). `204` on A/B or a `23502` on C = **vulnerable**; `401/403/42501` = protected.
```bash
SB=https://fjsytcmcxapfbrwvawmu.supabase.co/rest/v1
K='<public anon key from the repo>'
curl -s -o /dev/null -w "UPDATE -> %{http_code}\n" -X PATCH "$SB/observations?id=eq.-1" \
  -H "apikey: $K" -H "Authorization: Bearer $K" -H "Content-Type: application/json" \
  -H "Prefer: return=minimal" --data '{"value":0}'
curl -s -o /dev/null -w "DELETE -> %{http_code}\n" -X DELETE "$SB/observations?id=eq.-1" \
  -H "apikey: $K" -H "Authorization: Bearer $K"
curl -s -w "\nINSERT -> %{http_code}\n" -X POST "$SB/observations" \
  -H "apikey: $K" -H "Authorization: Bearer $K" -H "Content-Type: application/json" \
  --data '{"indicator_id":"__probe__"}'
```

### Phase 1 — Stop active harm (CRITICAL)
#1 DB lockdown · #2 vintages forgeable · #3 stored XSS · #136–#140 `/ask` endpoint · #14 wrong MPR · #79 1,000× balance-sheet values · #37 2026-12-31 time bomb.

### Phase 2 — Data truth & the validation gap (the root cause)
Build a validation layer (#31): range checks, jump detection, unit checks, second-source cross-check. Then fix #15–#28, #80–#88, #116–#122, #135.

### Phase 3 — API & pipeline correctness
#4–#13, #29–#36, #40–#52, #89–#99, #123–#135.

### Phase 4 — Site, docs, hygiene, SEO/a11y
#53–#78, #100–#115.

---

## Findings

Legend — **[C]** critical · **[H]** high · **[M]** medium · **[L]** low

### A. Security
- **#1 [C]** Public anon key likely can write to `observations`/`indicators`/`data_sources`. *Where:* `project/database/setup.sql` (no `ENABLE ROW LEVEL SECURITY` on these tables), `project/database/seed/load_seed.py`. *Fix:* enable RLS with read-only policies on all public tables; move writes to a service-role key held only in CI secrets; never write with the anon key.
- **#2 [C]** Anyone can insert permanent forged history. *Where:* `setup.sql` (`GRANT INSERT … TO anon`, `vintages_insert … WITH CHECK (true)`). *Fix:* remove anon INSERT on `observation_vintages`; writes via service role only.
- **#3 [C]** Stored XSS — indicator names rendered as raw HTML. *Where:* `project/frontend/compare.html` (~L169, L195), `shared.js` (~L1061), `analytics.html` tooltips, `embed.html`. *Fix:* escape all DB-sourced strings before insertion (reuse `esc()` from briefing.html); prefer `textContent`.
- **#4 [H]** Vulnerable deps — `python-multipart==0.0.12`, `starlette==0.38.6`. *Where:* `requirements.txt`. *Fix:* upgrade (multipart ≥0.0.31, starlette/fastapi current); re-run `pip-audit`.
- **#5 [H]** Upload endpoints have no size limit. *Where:* `main.py` `validate_csv`, `ingest_csv`. *Fix:* cap request/file size; stream; reject oversized uploads early.
- **#6 [H]** Rate limit bypassable via spoofed `X-Forwarded-For`. *Where:* `render.yaml` (`--forwarded-allow-ips="*"`), `main.py` `gate()` (~L65). *Fix:* trust only Render's proxy; cap the limiter dict / use a TTL store.
- **#7 [C]** `/api/v1/ask` is unauthenticated. *Where:* `main.py` (~L1390). *Fix:* require a key, rate-limit, or take it offline (see #136).
- **#8 [H]** CPU-heavy endpoints (729-combo grid search per call; `/coverage` loads ~100 series). *Where:* `forecasting.py` `holt_winters`, `main.py` `get_coverage`. *Fix:* cache; cap series length; precompute coverage.
- **#9 [M]** Third-party scripts unpinned, no SRI, no CSP. *Where:* all `*.html` (`cdn.jsdelivr.net/npm/chart.js`). *Fix:* pin versions, add `integrity`/`crossorigin`, add a CSP.
- **#10 [M]** Public key hardcoded in 20+ files + silent fallback. *Where:* `main.py` (~L107), `load_seed.py` (~L34), every frontend file. *Fix:* single config/env; no production fallback secret.
- **#11 [M]** `.claude/settings.local.json` committed (auto-approves `git push`). *Fix:* `git rm --cached`; confirm `.gitignore` covers it.
- **#12 [H]** Unclaimed package names `npedata` (PyPI) / `@npedata/client` (npm). *Where:* `sdk/README.md`. *Fix:* register placeholders or stop advertising the install command (dependency-confusion risk).
- **#13 [M]** Personal data in public repo (matric no., email, 60 MB thesis). *Where:* `PROVENANCE.json`, `README.md`, `shared.js` console banner, `docs/`. *Fix:* remove PII from runtime; move `docs/` out of the product repo.

### B. Data accuracy
- **#14 [C]** MPR values wrong for 2025 + phantom Mar 2025 + no 2026. *Source of truth:* CBN MPC communiqués 158–160. Correct: Jul 2025 **27.50**, Sep 2025 **27.00**, Nov 2025 **27.00** (meeting 24–25 Nov). Remove the Sep 2023 and Mar 2025 phantom entries (#80). *Where:* `observations` (`mpr`).
- **#15 [H]** CPI revisions / rebasing not flagged. *Where:* inflation series + `data_sources.html` ("rebased in 2024" → released Feb 2025, base year 2024). *Fix:* annotate the Jan-2025 methodology break; correct the text.
- **#16 [H]** Methodology break not marked on charts; stats run across it. *Where:* inflation charts, correlation/percentile/reform calcs. *Fix:* add a break marker; segment or caveat cross-break stats.
- **#17 [H]** GDP growth stops Q4 2024; cites "2010 constant prices" (NBS rebased to 2019). *Fix:* add a source for 2025+; relabel base year; note the rebasing.
- **#18 [H]** Nominal GDP 2024 = 390.0 matches no WB figure; mixed vintages. *Fix:* re-pull a single consistent WB WDI vintage.
- **#19 [H]** Annual CBN statement changes unit in 1972 (pre-1972 mislabelled "₦ million"); 1961 missing. *Where:* `collectors/cbn_five_year_statement.py` (merges `URL_PRE1972`). *Fix:* normalise pre-1972 units or separate the series.
- **#20 [H]** `exchange_rate` / `fx_reserves` silently changed from monthly to mixed daily. *Where:* `collectors/cbn_exchange_rates.py`, `cbn_reserves.py`. *Fix:* split daily vs monthly into distinct indicator IDs; relabel.
- **#21 [H]** Reserves "blocked" column vs "block %" not in same unit. *Where:* `collectors/cbn_reserves.py`, reserves page. *Fix:* reconcile units; verify block% = blocked/gross.
- **#22 [M]** NFEM deals count mostly zero (312/348); "348 sessions to Apr 2026" but data to Nov 2026. *Fix:* fix the parse or drop the field; update copy.
- **#23 [M]** Seed missing data for ~9 indicators shown in dropdowns. *(See #114 — stale seed.)* *Fix:* regenerate seed from live, or hide empty indicators.
- **#24 [L]** Source label `WB` vs `World Bank` inconsistent. *Fix:* normalise in `collectors/base.py`.
- **#25 [H]** Stale series shown as "LIVE" (balance sheet Nov 2023, currency circ Aug 2024, annual stmts 2012, some GDP sectors 2014/2021). *Fix:* per-indicator freshness state; drop blanket "LIVE".
- **#26 [M]** "Currency in circulation" mislabelled "cash held outside banks". *Where:* `currency_circulation.html`. *Fix:* correct the definition.
- **#27 [M]** No per-value provenance (only "CBN"/"NBS"). *Fix:* store source publication/URL/date per observation.
- **#28 [H]** `.replace(",", ".")` corrupts thousands separators. *Where:* multiple collectors (`cbn_reserves.py` L61, `cbn_real_gdp.py`, etc.). *Fix:* strip thousands separators correctly (locale-aware parse).

### C. Pipeline & operations
- **#29 [H]** Collector reinserts full history into vintages every run (`start_year` unused). *Where:* `collectors/*` `fetch()`, `runner.py` `_upsert`. *Fix:* incremental collection; only new/changed rows to vintages.
- **#30 [H]** Failures silent (errors→JSON, exit 0; `pip install … || true`; no alerts). *Where:* `runner.py`, `.github/workflows/collect.yml`. *Fix:* fail the job on error; alert.
- **#31 [H]** Validation = format + dedupe only; no range/jump/unit/source checks. *Where:* `collectors/base.py` `normalize`, `main.py` ingest. *Fix:* **build the validation layer** (range bounds, Δ jump flags, unit sanity, second-source cross-check). This is the root-cause fix.
- **#32 [M]** Three input paths use different rules. *Where:* `validate_csv`, `ingest_csv`, collectors. *Fix:* one shared validator.
- **#33 [M]** `/ingest/csv` echoes raw row in errors. *Fix:* return row number + reason only.
- **#34 [H]** Keep-alive ineffective (cold starts, 500s, hangs observed). *Where:* `.github/workflows/keep-alive.yml`. *Fix:* paid tier or a real health check + alert.
- **#35 [M]** Depends on undocumented CBN `/api/GetAll*`; no terms check. *Fix:* document, add fallbacks, verify reuse terms.
- **#36 [M]** All free tiers; scheduled workflows auto-disable after ~60 days idle. *Fix:* paid hosting / activity keepalive / monitoring.
- **#37 [C]** Hardcoded `2026-12-31` end date (22× in `main.py`; filters in `interest_rate/multicurrency/reserves/assets_liabilities/briefing.html`; `mcp-server/index.js`; "2020–2026" labels). Breaks ~Jan 2027. *Fix:* compute "today"/dynamic ranges.
- **#38 [L]** `offline_backup/` is a stale full copy of the frontend. *Fix:* remove or regenerate from a build step.
- **#39 [H]** Dashboard and API fetch independently; fixes land in one only. *Fix:* dashboard should consume the API (or share one data layer).

### D. API correctness
- **#40 [C]** CBN balance-sheet unit wrong in API ("Naira" but stored ₦'000 → 1,000× low). *Where:* `main.py` `INDICATORS` + `/cbn-balance-sheet` (says "Naira Thousands") vs `/analytics` (says "Naira"). *Fix:* single unit source; convert consistently.
- **#41 [H]** YoY needs exact date a year prior (empty on weekends; 29 Feb → 500). *Where:* `main.py` `analytics_for`. *Fix:* nearest-prior match; guard leap day.
- **#42 [M]** Trend label uses fixed 0.05 threshold regardless of unit. *Fix:* normalise by series scale.
- **#43 [H]** Forecast dates wrong for daily series; MPR forecast meaningless; seasonality=7 on business days. *Where:* `forecasting.py`, `analytics_for`. *Fix:* align forecast step to real frequency; disable for event-driven series.
- **#44 [M]** "95%" band not a valid interval (z·σ·√h). *Fix:* proper prediction interval or relabel as heuristic.
- **#45 [M]** `/analytics` always "strong positive"; 500 on no overlap. *Where:* `main.py` `get_analytics`. *Fix:* derive wording from r; guard empty.
- **#46 [H]** Correlation mixes monthly inflation with single-day FX. *Fix:* align frequencies before correlating.
- **#47 [H]** Lead/lag nonsense (levels, lags in observations not months). *Where:* `forecasting.cross_correlation`, `/leadlag`. *Fix:* detrend/difference; lag in time units; label clearly.
- **#48 [M]** p-values assume independence (autocorrelated series). *Fix:* caveat or use HAC/effective-N.
- **#49 [M]** `/coverage` only hardcoded list + 2020 start; 500 on wide range. *Fix:* derive from DB; paginate.
- **#50 [L]** Endpoint count inconsistent (root 17 / docs 15 / actual 28); version "1.0.0"; no changelog. *Fix:* single source; add changelog.
- **#51 [L]** Docs link `/api/v1/` → 404. *Fix:* fix link or add route.
- **#52 [L]** Docs say "no rate limits"; code enforces 120/min. *Fix:* correct docs.

### E. Website bugs
- **#53 [H]** 1,000-row cap breaks homepage/exchange/reserves/briefing/embed. *Where:* dashboard fetches lack pagination — `shared.js` `sb()` (~L273), `index.html` (~L555), `exchange_rate.html` (~L82), `embed.html`. *Fix:* paginate client fetches (mirror API `_paginate`) or go through the API.
- **#54 [H]** Reform Impact wrong ("depreciation ~0%", reserves "—"; "before" averaged from 2003). *Where:* `reform_impact.html`. *Fix:* fix pagination (#53) + constrain the before-window to the stated range.
- **#55 [M]** Reform Impact gives investment advice (contradicts "not financial advice"). *Fix:* remove/neutralise.
- **#56 [H]** Reserves "Monthly" table is daily rows, all same month; MoM is day-to-day. *Where:* `reserves.html`. *Fix:* correct grouping/labels.
- **#57 [M]** "Total observations: NaN" (`Number('12,100')`). *Where:* `index.html` loadCoverage. *Fix:* parse without comma / show "—" until loaded.
- **#58 [M]** Hardcoded counts/window ("122 indicators", "12,100 records", "1960 – Apr 2026"). *Fix:* compute from data.
- **#59 [M]** Caption text contradicts live data on several pages. *Fix:* compute captions or remove stale numbers.
- **#60 [M]** "₦461 → ₦1,600+ within months" vs own data. *Fix:* correct narrative to data.
- **#61 [M]** GDP table labels quarters as months; subtitle 2020–2026 but data to 2024. *Where:* `gdp.html`. *Fix:* quarter labels; correct subtitle.
- **#62 [L]** Currency-circ dip dated both Feb and Jan. *Fix:* pick the correct month.
- **#63 [L]** Converter shows "1 NGN = 0.00 USD". *Where:* `currency_converter.html`. *Fix:* more precision / show inverse.
- **#64 [M]** Slow pages (double fetch, all columns, no cache). *Where:* `inflation.html`, `shared.js`. *Fix:* dedupe fetch, select needed columns, cache.
- **#65 [M]** Homepage count query 500s (`select=count`). *Fix:* use `Prefer: count=exact` HEAD or API.
- **#66 [H]** Charts have no text alt; 100+ elements <11px; About claims WCAG AA. *Fix:* add aria/table views; raise min font to ≥12px; re-test or drop the claim.
- **#67 [M]** Scroll reveal leaves content at opacity 0 (blank until fade). *Where:* `.reveal` in `style.css`/`shared.js`. *Fix:* reveal on load if in viewport; respect reduced-motion.
- **#68 [M]** Mobile: overlapping labels, clipped markers, wrapping badge, back-to-top over menu, no close icon. *Fix:* responsive ticks/labels, z-index, toggle icon state.
- **#69 [L]** Sitemap stale (missing roadmap, includes embed, lastmod July 2026). *Fix:* regenerate in CI.
- **#70 [M]** "LIVE" badge on every page incl. old data. *Fix:* tie to real freshness.

### F. Claims, docs, quality
- **#71 [H]** About page contradicts code (forecast, test count, "collected by hand", no-AI, "audit reconciled everything"). *Fix:* rewrite to match reality.
- **#72 [L]** Roadmap/What's New stale. *Fix:* update.
- **#73 [M]** Still presents as a student project ("FYP", "prototype", matric in console). *Fix:* decide product vs project framing consistently.
- **#74 [L]** Licence mismatch (repo Apache-2.0 vs `mcp-server/package.json` MIT). *Fix:* align.
- **#75 [H]** No terms/data-licence page; CBN/NBS reuse terms unaddressed. *Fix:* add terms + attribution + disclaimer.
- **#76 [M]** Error reporting needs GitHub; no correction log. *Fix:* add a public "report an error" path + log.
- **#77 [H]** Tests/lint guard nothing real (`ruff … || true`; 117 fake-data tests; deploy skips tests). *Fix:* block on lint/tests; add value-vs-source tests; gate deploy on tests.
- **#78 [M]** Unmaintainable (`main.py` 126 KB; 22 pages copy logic). *Fix:* modularise; shared JS module.

### G. Data integrity (deeper)
- **#79 [C]** ~14 CBN balance-sheet series shown/served 1,000× too small. *Where:* `shared.js` `npeScale` (~L497) only matches some IDs; API unit metadata. *Fix:* unit metadata per indicator, applied everywhere.
- **#80 [H]** MPR history includes a Sep 2023 meeting that never happened. *Fix:* delete that observation (see #14).
- **#81 [M]** MPR uses 3 date conventions; May 2020 duplicated; inconsistent holds. *Fix:* one convention; dedupe.
- **#82 [H]** Nothing collects MPR from 2020 on (`sources_scaffold.py` stubs run daily, yield nothing). *Fix:* real MPC collector or scheduled manual update + staleness alert.
- **#83 [H]** No collector for `gdp_growth`/`gdp_usd`. *Fix:* add NBS GDP + WB collectors.
- **#84 [M]** GDP series use incompatible date conventions (quarter-start vs -end; annual 01-01 vs 12-31). *Fix:* standardise.
- **#85 [H]** Seed no longer reproduces the DB (126 vs ~438); no restorable backup. *Fix:* regenerate seed from live; automate backups.
- **#86 [H]** `setup.sql` ≠ live schema (no `concept` column; ~312 indicators never migrated). *Fix:* reconcile schema; add migrations.
- **#87 [M]** Correlation published as 0.96/0.70/0.6162 across surfaces. *Fix:* one computed value; detrended caveat.
- **#88 [M]** API analytics self-contradict (trend "rising" vs negative YoY; forecast dates; context window). *Fix:* flows from #41–#47.

### H. Pipeline code bugs
- **#89 [H]** Collector "hard timeout" doesn't actually bound hangs; no `timeout-minutes`. *Where:* `dmo_public_debt.py`/`fmdq_nibor.py`/`nbs_cpi_state.py` `_get`, `collect.yml`. *Fix:* real timeout (signal/process) + job `timeout-minutes`.
- **#90 [M]** Catch-all `continue` hides failures; FMDQ 14-day lookback loses data. *Fix:* record failures; widen/backfill lookback.
- **#91 [M]** WB collector hardcodes `end_year=2026`. *Where:* `collectors/world_bank.py`. *Fix:* dynamic.
- **#92 [M]** NIBOR redistribution rights unchecked. *Fix:* verify FMDQ terms.
- **#93 [H]** Deploy skips tests; old unpinned `peaceiris` action with `contents: write`. *Where:* `deploy.yml`. *Fix:* gate on tests; pin SHAs; least privilege.
- **#94 [M]** Cloudflare mirror is an older build; "premier platform" claim. *Fix:* deploy mirror from CI; fix copy.

### I. Statistics code
- **#95 [M]** Forecast over-extrapolates (no trend weight <0.1, no damping). *Where:* `forecasting.holt_winters`. *Fix:* add damped trend; widen grid.
- **#96 [M]** Trend fit ignores dates (row index not time). *Where:* `forecasting.py`, `shared.js` `npeStats`. *Fix:* regress on time.
- **#97 [M]** Site (population) vs API (sample) std dev differ. *Fix:* one definition.
- **#98 [M]** Frequency guessed from median gap → mixed series treated daily. *Fix:* store frequency per indicator.
- **#99 [M]** Site YoY builds date by string → empty for daily. *Fix:* nearest-prior match.

### J. SDK / MCP / hygiene
- **#100 [M]** SDK timeouts wrong (Py 30s < cold start; JS none). *Where:* `sdk/python/npedata/`, `sdk/javascript/index.mjs`. *Fix:* raise/ add timeouts + retry.
- **#101 [M]** No SECURITY/CONTRIBUTING/CHANGELOG/CoC. *Fix:* add, incl. vuln-report path.
- **#102 [L]** No data-correction issue template. *Fix:* add.
- **#103 [M]** No security headers; slow even warm. *Where:* `main.py` middleware. *Fix:* add headers; cache.
- **#104 [L]** `/api/v1/` 404 but docs link it. *Fix:* route or relink.
- **#105 [H]** No privacy notice; third-party fonts/CDN leak IPs; NDPA. *Fix:* self-host fonts; add privacy notice.
- **#106 [M]** Supervisor named in public repo docs. *Fix:* remove PII.
- **#107 [M]** Anon key non-expiring + in 299 commits (unrotatable). *Fix:* rotate after RLS; accept history exposure. (No service-role/Anthropic key found in history — good.)
- **#108 [M]** Vintages has no retention/compaction. *Fix:* retention policy.
- **#109 [L]** Dead import in `main.py`; duplicated line in `_z_for`. *Fix:* clean up.
- **#110 [H]** Tests cover nothing that broke. *Fix:* add real data/unit/website tests.
- **#111 [H]** Units defined in 3 disagreeing places. *Fix:* single unit registry (drives #40, #79).
- **#112 [M]** Stats code triplicated (`forecasting.py`/`shared.js`/`embed.html`). *Fix:* one source.
- **#113 [M]** GDP sector IDs use two schemes. *Fix:* canonical IDs.
- **#114 [L]** (Correction to #23) live API has data for e.g. `gdp_agriculture`; seed is stale.
- **#115 [L]** (Superseded by #136) `/ask` now shown to have a live key.

### K. Data contradicts itself
- **#116 [H]** Multi-currency breaks buy ≤ central ≤ sell on 9 dates; absurd spreads (SDR). *Where:* `cbn_exchange_rates.py` + source data. *Fix:* validate ordering; drop/repair bad rows.
- **#117 [M]** NFEM closing outside own high–low on 4 days. *Fix:* validate low ≤ close ≤ high.
- **#118 [M]** Core inflation Dec 2024 = 28.4 (NBS 29.28). *Fix:* correct from NBS.
- **#119 [H]** Daily reserves rows don't reconcile (blocked $0 vs 0.53%). *Where:* `cbn_reserves.py`. *Fix:* unit fix + reconciliation check.
- **#120 [M]** OMO "avg rate" unweighted across tenors. *Where:* `cbn_omo.py`. *Fix:* weight or relabel.

### L. Collectors
- **#121 [M]** Exchange-rate collector stores date unparsed; 80 conflicting (currency,date) pairs last-wins unlogged. *Where:* `cbn_exchange_rates.py`. *Fix:* parse+validate date; log conflicts.
- **#122 [H]** >70k rows/day into vintages (>25M/yr). *Fix:* incremental (ties to #29).

### M. Broken features (live)
- **#123 [H]** "Download CSV" buttons empty/truncated (no date params → 2020 default; cross-domain `download` ignored). *Where:* `*.html` `.btn-download` hrefs. *Fix:* pass full date range; same-origin proxy or generate client-side.
- **#124 [M]** `/api/v1/nfem` labels every field "NGN per USD" (incl. counts/turnover). *Where:* `main.py`. *Fix:* per-field units.
- **#125 [M]** Balance-sheet unit differs across endpoints. *Fix:* unify (ties to #40, #111).
- **#126 [H]** Reconcile compares different things (monthly YoY vs annual avg; Q vs annual). *Where:* `reconcile_concept`. *Fix:* only reconcile same-frequency/definition series.
- **#127 [M]** `/gdp-sectors` serves 7 stale series, no deprecation. *Fix:* deprecate or refresh.
- **#128 [L]** Site says 3 sources; data has IMF/FMDQ/DMO too. *Fix:* update copy.
- **#129 [M]** Status page can't detect broken mirror (no-cors → always "Online"); only 5-series freshness. *Where:* `status.html`. *Fix:* real checks; collector-ran timestamp.
- **#130 [M]** Converter mixes dates; shows broken SDR/CHF spreads. *Fix:* stale warning; fix data (#116).
- **#131 [M]** "Cite" credits CBN/NBS as authors of NPEDATA-altered data; wrong year. *Where:* `shared.js` cite tool. *Fix:* cite NPEDATA + original source + publication date.
- **#132 [M]** Event markers omit CPI rebasing / GDP rebasing / subsidy removal. *Where:* `shared.js` `NPE_EVENTS`. *Fix:* add them.
- **#133 [H]** AI fallback uses non-existent IDs (`gdp`, `interest_rate`); raw provider error shown. *Where:* `main.py` `ask_the_data`, `analytics.html`. *Fix:* correct IDs; generic error.
- **#134 [L]** Briefing "Print/PDF" has almost no print CSS. *Where:* `briefing.html`/`style.css`. *Fix:* print stylesheet.
- **#135 [H]** Collector-vs-display unit mismatch is a whole class (#40/#79/#119/#125). *Fix:* unit registry + a test asserting collector unit == display unit.

### N. Live `/ask` endpoint
- **#136 [C]** AI assistant broken for all users (key set, account out of credits → 37s then 502). *Fix:* disable the feature until funded + secured, or handle 502 gracefully.
- **#137 [C]** Leaks backend billing/provider state to anonymous callers. *Where:* `main.py` `ask_the_data` (raises upstream detail). *Fix:* never surface upstream errors; log server-side, return generic.
- **#138 [C]** Open-endpoint cost risk armed (empty wallet is the only guard). *Fix:* auth + rate limit before adding credits (#7).
- **#139 [H]** Cheap DoS — one anon request holds the single worker ~37s. *Fix:* auth, timeout, concurrency cap.
- **#140 [H]** No security headers confirmed live. *Fix:* add `X-Content-Type-Options`, `X-Frame-Options`, HSTS, CSP (ties to #103).

---

## Known non-issue (do not "fix")
The two-tone homepage KPI row is a count-up animation caught mid-frame, not a bug.

## Not yet verified
- **#1** (DB writability) — confirm in Phase 0 before assuming.
- Load behaviour under concurrency — not tested (don't load-test the free tier).

*Audit date: 2026-11-27. Live values may have shifted; re-check before fixing data items.*
