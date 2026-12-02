# Security Policy

NPEDATA is a public, read-only economic-data platform. There is no user authentication,
no accounts, and no private user data to protect — the main things worth reporting here
are vulnerabilities that could let someone write/corrupt the public dataset, exfiltrate
anything from the hosting infrastructure, or compromise the CI/CD pipeline that deploys
this site.

## Reporting a vulnerability

Please report security issues privately rather than opening a public GitHub issue, so
there's time to fix them before they're public:

- Preferred: use GitHub's private vulnerability reporting for this repository
  ([Security tab → Report a vulnerability](https://github.com/ANTD-CR7/nigerian-dashboard/security/advisories/new)).
- Otherwise: open a regular issue that describes the *category* of problem without
  including exploit details, and ask for a private channel to share specifics.

Please include, where relevant: the affected endpoint/page, steps to reproduce, and the
potential impact. A proof-of-concept is welcome but please don't run anything destructive
or load-test the live API — see "Scope" below.

## Scope

**In scope:**
- Anything that could write, modify, or delete data in the live database without
  authorization.
- Authentication/authorization bypass (there currently is none by design, but a path
  that defeats a *future* auth mechanism would count).
- Server-side request forgery, injection, or remote code execution in the API
  (`main.py`) or the collectors.
- Supply-chain issues in this repo's own dependencies or GitHub Actions workflows.
- Anything that could expose secrets (service-role keys, API keys) from CI or the
  deployed services.

**Out of scope / please don't:**
- Load-testing or denial-of-service testing against the live API (Render free tier) or
  the live database — this costs money and degrades the service for everyone. Report the
  theoretical issue instead (e.g. "there's no rate limit on X") rather than demonstrating
  it live.
- Exercising `/api/v1/ask` against a funded key to run up a bill.
- Social engineering, physical attacks, or attacks on GitHub/Render/Supabase/Netlify/
  Cloudflare's own infrastructure (report those to the platform, not here).
- Findings that only affect the stale repo seed data or offline/demo scripts, with no
  path to the live site.

## What to expect

This is a single-maintainer student project, not a company with an SLA. There's no bug
bounty. What you can expect: an acknowledgement, a good-faith attempt to understand and
fix a genuine report, and credit (if you want it) once it's resolved.
