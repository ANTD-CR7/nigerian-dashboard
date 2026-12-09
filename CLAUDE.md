# CLAUDE.md — working rules for this repo (NPEDATA)

This is a **live, public** economic-data platform (dashboard + Open API + daily collectors)
whose figures carry official **CBN / NBS / World Bank** labels. People may make decisions on
these numbers, so correctness and safety outrank speed. A full audit lives in
`AUDIT_FINDINGS.md` (140 findings) — read it before remediation work.

## Hard rules (never break)

1. **Never run write / UPDATE / DELETE / INSERT against the live Supabase database.**
   The public anon key is in the repo, and `observation_vintages` is append-only and
   **irreversible by design** — a bad test write can never be undone. Verify RLS via the
   Supabase dashboard (Advisors → Security) or the non-destructive probe in
   `AUDIT_FINDINGS.md` (Phase 0). Schema changes go through migration files, reviewed first.
2. **Never correct an economic figure from memory or from an LLM.** Every data change must be
   verified against the official primary source (CBN MPC communiqué, NBS CPI/GDP report,
   World Bank WDI) and the source cited in the commit message. A wrong "fix" under an
   official label is worse than the original bug.
3. **Work on a branch; never push to `main` directly.** `.github/workflows/deploy.yml`
   auto-publishes `project/frontend/` to production on every push to `main`. Open a PR; let a
   human review and merge.
4. **Never commit secrets.** The exposed anon key must only be rotated *after* RLS is enabled
   (#1, #107). Do not add service-role keys, API keys, or `.env` to the repo.
5. **Do not load-test the live API** (Render free tier) or exercise the `/ask` endpoint
   against a funded key without explicit approval — both cost money or degrade service.

## Architecture facts (so you don't waste effort or reintroduce bugs)

- **The dashboard and the API read the database independently** (`project/frontend/shared.js`
  + `*.html` talk to Supabase directly; `main.py` is a separate FastAPI service). A fix in
  one does **not** reach the other — change both, or route the dashboard through the API.
- **Units are the #1 source of silent errors.** They're defined in three places that
  disagree: `main.py` `INDICATORS`, `project/database/seed/indicators.csv`, and
  `shared.js` `npeScale`/`npeFormat`. Introduce a single unit registry and apply it
  everywhere (#40, #79, #111, #135). Many series are stored scaled (₦'000, ₦ millions).
- **The repo seed is stale** (126 indicators) vs the **live DB** (~438). The live database is
  the source of truth for current values; do not assume `seed == live` (#85, #86).
- **Stats logic is triplicated** (`forecasting.py`, `shared.js`, `embed.html`) and already
  drifts — change all copies or consolidate (#112, #97).
- **Hardcoded `2026-12-31` / "2020–2026"** appears across `main.py`, several page filters, and
  `mcp-server/index.js`; it breaks in Jan 2027 (#37). Prefer dynamic/relative dates.

## Definition of done for any change

- Dashboard and API stay consistent.
- Data changes cite a primary source and pass range/sanity checks.
- Tests run and pass (don't rely on the suite — it uses fake data today; add real checks).
- No secret committed; no live-DB write performed.
- PR description lists the `AUDIT_FINDINGS.md` IDs addressed.

## Order of work

Follow the phases in `AUDIT_FINDINGS.md`: Phase 0 (confirm #1) → Phase 1 (CRITICAL) →
Phase 2 (data validation) → Phase 3 (API/pipeline) → Phase 4 (site/docs/hygiene).
Do not start cosmetic work while critical items are open.
