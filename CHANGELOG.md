# Changelog

All notable changes to the NPEDATA Open API and platform. Format loosely follows
[Keep a Changelog](https://keepachangelog.com/). The API's own `version` field
(served at `GET /`) matches the version heading below it.

## [1.1.0] — 2026-12

Security, data-accuracy and hygiene remediation following a 140-finding external
audit (`AUDIT_FINDINGS.md`). Highlights:

- **Database**: Row Level Security enabled on all public tables; the anon key
  can no longer write anything (audit #1/#2).
- **Data corrections**: 2025 Monetary Policy Rate values and a phantom March
  2025 meeting fixed per CBN MPC Communiqués 158–160 (#14); ~34 CBN
  balance-sheet/FX-rate series relabelled to their correct unit, both in the
  API and the live database (#40/#79/#111/#135).
- **Validation layer**: new plausibility checks (range, scale/unit, jump
  detection) wired into `/api/v1/validate/csv`, `/api/v1/ingest/csv`, and the
  scheduled collector run (#31).
- **Security**: `X-Content-Type-Options`, `X-Frame-Options`,
  `Strict-Transport-Security`, `Referrer-Policy` and a CSP added to every
  response (#103/#140); a stored-XSS path via unescaped indicator
  names/categories fixed (#3); CSV upload size cap and a dedicated,
  much-stricter rate limit for `/api/v1/ask` added (#5/#136-#139); CDN
  scripts pinned to exact versions with Subresource Integrity hashes (#9);
  clickjacking fixed with real `Content-Security-Policy: frame-ancestors`
  headers on the Netlify and Cloudflare Pages mirrors.
- **Correctness**: the hardcoded `2026-12-31` default end-date (22+ call
  sites) replaced with a dynamic "today" (#37); this root endpoint's
  `endpoints` list and `version` are now derived from the actual registered
  routes/app version instead of three separately hand-maintained,
  disagreeing copies (#50).
- **CI/CD**: the "lint" check was advisory-only (`ruff check . || true`) and
  could never fail; now blocking, with the 120 real findings it was silently
  ignoring fixed first (#77). GitHub Pages deploy now requires tests + lint
  to pass first — previously unconditional on every push to `main` (#93).
- **Docs**: corrected false claims that data is "collected by hand" (#71)
  and that the API has no rate limits (#52).

## [1.0.0] — 2026 (pre-audit baseline)

Initial public release: dashboard + Open API covering CBN, NBS and World Bank
indicators for Nigeria, 2020–2026 case-study core plus select series back to
1960, with forecasting, correlation/lead-lag analytics, and an AI assistant.
