# Contributing to NPEDATA

Thanks for your interest — this is a single-developer open-source project, and issues and
PRs from outside are welcome. A few things that make contributing here smoother:

## Before you open a PR

1. **Open an issue first for anything non-trivial** (a new connector, a schema change,
   a significant refactor) so the approach can be agreed before you put in the work.
   Small, obvious fixes (typos, a broken link, a clear bug with an obvious fix) can
   skip straight to a PR.
2. **Never commit secrets.** No API keys, service-role keys, or `.env` files. The public
   Supabase anon key already in the repo is intentionally public (read-only, enforced by
   Row Level Security) — don't add anything that isn't meant to be public the same way.
3. **Data changes need a primary source.** Don't "correct" an economic figure from
   memory, intuition, or an LLM's output. Every data change must cite the official
   primary source (a CBN communiqué, an NBS report, World Bank WDI, etc.) in the PR/issue,
   and ideally link directly to the document. This applies to collectors, seed data, and
   any manual correction alike.
4. **Run the tests.** `pip install -r requirements-dev.txt && pytest -q` should pass
   before you open a PR. `ruff check .` must also be clean — it's a required, blocking
   CI check, not advisory.

## Workflow

- Fork or branch, make your change, open a PR against `main`.
- CI runs `pytest` (3.10/3.11/3.12) and `ruff`; both must pass before merge.
- `main` auto-deploys the dashboard to GitHub Pages (and its mirrors) on every merge, so
  PRs are reviewed by a human before merging, not auto-merged.
- No one but the maintainer can write to the live database — contributions that involve
  data changes go through a reviewed SQL migration/correction file, never a live write
  from a PR or CI job.

## What's useful to contribute

- New data connectors (see `collectors/` for the existing pattern) for official Nigerian
  economic data sources not yet covered.
- Bug fixes — broken charts, wrong labels, accessibility issues, anything in
  `AUDIT_FINDINGS.md` that's still open.
- Documentation improvements, including to this file.
- Tests — the existing suite is real (not fake-data smoke tests), and more real
  regression coverage is always welcome.

## What's probably out of scope

- A rewrite of the core architecture (dashboard talks to Supabase directly, API is a
  separate FastAPI service) without discussing it first — it's a deliberate tradeoff, not
  an oversight (see `CLAUDE.md`'s "Architecture facts").
- Turning this into a different kind of product (e.g. adding user accounts, AI/ML
  features beyond the existing grounded assistant) — it's scoped as a data aggregation
  and open-API platform.

## License

By contributing, you agree your contribution is licensed under this project's Apache
License, Version 2.0 (see `LICENSE`).
