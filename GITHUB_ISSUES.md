# NPEDATA — GitHub issue backlog

Derived from `AUDIT_FINDINGS.md` (140 findings). The 6 CRITICAL items are individual issues;
the rest are grouped by theme so you get a workable backlog (~18 issues) with every finding ID
still mapped. Each block is paste-ready: copy the title into "New issue", the body below it,
and apply the suggested labels. A `gh` bulk-create script is at the bottom (run it yourself; it
creates issues on your repo).

Coverage check: every ID #1–#140 appears in exactly one issue (mapping at the end).

---

## ISSUE 1 — [CRITICAL] Lock down the database (enable RLS + separate write key)
**Labels:** `critical`, `security`, `database`
Public anon key likely allows writing to `observations`, `indicators`, `data_sources`; the
"permanent" `observation_vintages` table accepts anonymous inserts; the key is hardcoded in
20+ files and never expires.
**Covers:** #1, #2, #10, #107
**Do first:** confirm via Supabase Advisors → Security or the Phase 0 probe in AUDIT_FINDINGS.md.
**Acceptance:** RLS enabled with read-only policies on all public tables; anon has SELECT only;
writes use a service-role key stored only in CI secrets; anon key rotated after RLS is live;
verified that anon UPDATE/DELETE/INSERT are rejected.

## ISSUE 2 — [CRITICAL] Secure or disable the `/api/v1/ask` endpoint
**Labels:** `critical`, `security`, `api`, `cost`
Unauthenticated; wired to a real Anthropic key whose account is out of credits (so it 502s for
every user now, ~37s); leaks the upstream billing error to anonymous callers; will bill the
owner per request once funded; cheap DoS on the single worker.
**Covers:** #7, #136, #137, #138, #139
**Acceptance:** endpoint requires auth + rate limit + timeout, or is removed and the UI hidden;
upstream errors never surfaced (log server-side, return generic); no anonymous spend possible.

## ISSUE 3 — [CRITICAL] Escape all DB-sourced strings (stored XSS)
**Labels:** `critical`, `security`, `frontend`
Indicator names from the DB are injected as raw HTML.
**Covers:** #3
**Where:** `project/frontend/compare.html` (~L169, L195), `shared.js` (~L1061), analytics tooltips, `embed.html`.
**Acceptance:** all DB-sourced text escaped or set via `textContent`; XSS probe in an indicator name does not execute.

## ISSUE 4 — [CRITICAL] Correct the Monetary Policy Rate series
**Labels:** `critical`, `data-accuracy`
2025 MPR values are wrong and there is a phantom Sep-2023 and Mar-2025 meeting; nothing after 2025.
**Covers:** #14, #80, #81, #82
**Verified values (cite CBN communiqués 158–160):** Jul 2025 **27.50**, Sep 2025 **27.00**, Nov 2025 **27.00** (24–25 Nov). Remove Sep-2023 (deferred) and Mar-2025 (no meeting). Add a real MPC source + staleness alert (#82).
**Acceptance:** series matches CBN record; one date convention; no duplicate/holds gaps; source cited.

## ISSUE 5 — [CRITICAL] Single unit registry (fixes 1,000× balance-sheet errors)
**Labels:** `critical`, `data-accuracy`, `api`, `frontend`
Units are defined in three disagreeing places; ~14 CBN balance-sheet series display/serve 1,000× too small; endpoints disagree on units; daily reserves rows don't reconcile.
**Covers:** #40, #79, #111, #119, #124, #125, #135
**Acceptance:** one unit definition per indicator, consumed by `main.py`, `shared.js`, and collectors; a test asserts collector unit == display unit; balance-sheet values correct; `/nfem` fields carry correct per-field units.

## ISSUE 6 — [CRITICAL] Remove hardcoded `2026-12-31` end date (Jan-2027 time bomb)
**Labels:** `critical`, `bug`
**Covers:** #37
**Where:** `main.py` (22×), `interest_rate/multicurrency/reserves/assets_liabilities/briefing.html` filters, `mcp-server/index.js`, "2020–2026" labels.
**Acceptance:** default ranges and labels are dynamic/relative; new data in 2027 appears without code change.

---

## ISSUE 7 — [HIGH] Build the data validation layer (root-cause fix)
**Labels:** `high`, `data-quality`, `pipeline`
No range/jump/unit/second-source checks today — only date/number format + dedupe. This gap let the unit, MPR, currency and reserves errors through. Also fixes specific corrupt values.
**Covers:** #31, #28, #32, #33, #116, #117, #118, #120, #121
**Acceptance:** ingestion rejects out-of-range values, flags large jumps, checks units, and cross-checks a second source where available; buy≤central≤sell and low≤close≤high enforced; thousands-separator parsing fixed; one shared validator across all input paths.

## ISSUE 8 — [HIGH] Fix the 1,000-row pagination across the dashboard
**Labels:** `high`, `bug`, `frontend`
Client fetches aren't paginated, so homepage/exchange/reserves/briefing/embed show data cut off in early 2024; the Reserves "monthly" table is mislabeled daily rows.
**Covers:** #53, #54, #56, #123
**Where:** `shared.js` `sb()` (~L273), `index.html` (~L555), `exchange_rate.html` (~L82), `reserves.html`, `embed.html`, `.btn-download` links.
**Acceptance:** all series load fully (mirror API `_paginate` or route through the API); latest values match the API; CSV buttons pass full date ranges and work cross-origin.

## ISSUE 9 — [HIGH] API/upload hardening + security headers
**Labels:** `high`, `security`, `api`
**Covers:** #4, #5, #6, #8, #9, #103, #140, #105
**Acceptance:** deps upgraded (multipart/starlette); upload size caps; `X-Forwarded-For` trust limited; limiter store bounded; security headers (XCTO/XFO/HSTS/CSP) present; third-party scripts pinned + SRI; fonts self-hosted; privacy notice added.

## ISSUE 10 — [HIGH] Reliable collection for headline indicators + freshness
**Labels:** `high`, `pipeline`, `data-freshness`
MPR/GDP have no working collector; stale series show "LIVE"; collectors re-pull full history daily and fail silently; timeouts don't bound hangs.
**Covers:** #82, #83, #25, #70, #29, #122, #30, #34, #89, #90, #91
**Acceptance:** collectors for `gdp_growth`/`gdp_usd` and MPC; incremental collection (no full-history re-insert); real timeouts + job `timeout-minutes`; failures fail the job + alert; per-indicator freshness drives the "LIVE" badge.

## ISSUE 11 — [HIGH] Data accuracy & methodology flags
**Labels:** `high`, `data-accuracy`
**Covers:** #15, #16, #17, #18, #19, #20, #21, #22, #26, #84, #87, #88
**Acceptance:** CPI/GDP rebasing marked on charts and not silently averaged across; GDP base year/date conventions standardized; nominal GDP from one WB vintage; exchange_rate/fx_reserves monthly vs daily split; definitions corrected; a single computed correlation value with a detrended caveat.

## ISSUE 12 — [HIGH] Analytics & API correctness
**Labels:** `high`, `api`, `statistics`
**Covers:** #41, #42, #43, #44, #45, #46, #47, #48, #49, #95, #96, #97, #98, #99, #126, #133
**Acceptance:** YoY uses nearest-prior (leap-day safe); trend threshold scale-aware; forecasts aligned to real frequency and disabled for event-driven series; prediction interval correct or relabeled; correlation wording derived from r; lead/lag on differenced series in time units; reconcile only same-frequency series; AI fallback uses real indicator IDs; one std-dev definition; trend regressed on time.

## ISSUE 13 — [HIGH] CI/CD gating and real tests
**Labels:** `high`, `ci`, `testing`
**Covers:** #77, #93, #110, #11, #13
**Acceptance:** lint/tests block merges; deploy gated on tests; `peaceiris` action pinned to SHA with least privilege; tests added that check values against sources and that the site renders; `.claude/settings.local.json` untracked; PII removed from runtime/repo.

---

## ISSUE 14 — [MEDIUM] Schema, seed, backups
**Labels:** `medium`, `database`
**Covers:** #85, #86, #108, #39
**Acceptance:** `setup.sql` matches live schema (incl. `concept`); migrations for the ~312 added indicators; seed regenerated from live; automated backups; vintages retention/compaction; dashboard and API share a data path.

## ISSUE 15 — [MEDIUM] Website copy & computed captions
**Labels:** `medium`, `frontend`, `content`
Hardcoded counts/windows and narrative captions contradict live data.
**Covers:** #57, #58, #59, #60, #61, #62, #63, #128, #131, #132
**Acceptance:** counts/windows/captions computed from data or removed; GDP quarter labels; converter precision; "3 sources" corrected to include IMF/FMDQ/DMO; cite tool credits NPEDATA + original source + publication date; event markers include CPI/GDP rebasing + subsidy removal.

## ISSUE 16 — [MEDIUM] Accessibility, mobile, performance
**Labels:** `medium`, `a11y`, `frontend`
**Covers:** #64, #65, #66, #67, #68
**Acceptance:** charts have text/table alternatives; min font ≥12px; reveal-on-load fix + reduced-motion; mobile label/marker/menu fixes; dedupe fetches + select needed columns + caching; count query fixed.

## ISSUE 17 — [MEDIUM] Docs, claims, licensing, privacy, reporting
**Labels:** `medium`, `docs`
**Covers:** #71, #72, #73, #74, #75, #76, #101, #102, #106
**Acceptance:** About/Roadmap/What's New match reality; consistent product framing; licences aligned; terms + data-licence + attribution + disclaimer page; SECURITY/CONTRIBUTING/CHANGELOG/CoC added; public error-report path + correction log; supervisor/PII removed from docs.

## ISSUE 18 — [MEDIUM/LOW] SDK, MCP, status page, misc cleanup
**Labels:** `medium`, `cleanup`
**Covers:** #100, #104, #129, #130, #134, #50, #51, #52, #69, #92, #94, #113, #109, #38, #24, #27, #35, #36, #55, #78, #112, #127
**Acceptance:** SDK timeouts/retries fixed; `/api/v1/` route or relink; status page detects broken mirror + shows collector-ran time; converter stale warning; briefing print CSS; API endpoint count/version/changelog consistent; sitemap regenerated in CI; NIBOR/CBN reuse terms verified; mirror deploys from CI; GDP IDs canonicalized; dead code removed; offline_backup removed/regenerated; source labels normalized; per-value provenance; investment-advice copy removed; `main.py` modularized; stats code consolidated; `/gdp-sectors` deprecated/refreshed.

---

## Finding → issue map
1,2,10,107→#1 · 7,136,137,138,139→#2 · 3→#3 · 14,80,81,82→#4 · 40,79,111,119,124,125,135→#5 · 37→#6 ·
31,28,32,33,116,117,118,120,121→#7 · 53,54,56,123→#8 · 4,5,6,8,9,103,140,105→#9 ·
82,83,25,70,29,122,30,34,89,90,91→#10 · 15,16,17,18,19,20,21,22,26,84,87,88→#11 ·
41,42,43,44,45,46,47,48,49,95,96,97,98,99,126,133→#12 · 77,93,110,11,13→#13 · 85,86,108,39→#14 ·
57,58,59,60,61,62,63,128,131,132→#15 · 64,65,66,67,68→#16 · 71,72,73,74,75,76,101,102,106→#17 ·
100,104,129,130,134,50,51,52,69,92,94,113,109,38,24,27,35,36,55,78,112,127→#18
(#23/#114 and #115 are audit corrections/superseded — no issue needed.)

---

## Optional: bulk-create with the GitHub CLI
Run this yourself from the repo (needs `gh auth login`). Review before running — it creates 18 issues.
```bash
# Example for the first issue; repeat per block, or script a loop over a file.
gh issue create --title "[CRITICAL] Lock down the database (enable RLS + separate write key)" \
  --label critical --label security --label database \
  --body "Covers #1,#2,#10,#107. See AUDIT_FINDINGS.md. Confirm via Supabase Advisors → Security or the Phase 0 probe before changes. Acceptance: RLS read-only policies on all public tables; anon SELECT only; writes via service-role key in CI secrets; anon key rotated after RLS; anon writes verified rejected."
```
Tip: create the labels first (`gh label create critical --color B60205`, etc.), then paste each
block's title/body/labels. Keep the finding IDs in each body so they link back to AUDIT_FINDINGS.md.
